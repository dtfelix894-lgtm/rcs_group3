"""
阶段二：推荐算法离线预计算与精排模型训练（第一、二梯队升级版）

核心升级：
1. 贝叶斯加权热门得分 hot_score：W = v/(v+m) * R + m/(v+m) * C
2. 字段加权 Word TF-IDF (title 3x, brand 2.5x, sub_category 2x, tags 2x, description 0.6x)
   + 轻量稠密语义向量 E_sem (Word TF-IDF + Char-ngram TF-IDF -> TruncatedSVD 128维 + L2 归一化)
3. 协同过滤增强：
   - ItemCF-IUF（w_u = 1 / log(1 + |N(u)|) 抑制刷单高活水军）
   - Swing 相似度（对高活跃公共用户对施加 1 / (1 + |common_items(u,v)|) 惩罚并结合收缩余弦）
   - 多跳潜在协同 SVD（度 >= 3 活跃物品交互子矩阵 -> TruncatedSVD 64维 + L2 归一化）
4. 置信度自适应动态融合：
   alpha_i = (d_i / (d_i + beta)) * W_cf
   S_hybrid = (1 - alpha_i) * S_content + alpha_i * S_cf
5. 离线同款规格变体去重（canonical_title）：
   剥离 pack of N / 容量单位 / 括号规格 / 纯数字等，Top-20 邻居中每个 canonical_title 至多保留 1 个最高分变体
6. 离线两阶段精排 LogisticRegression 训练：
   基于训练集正样本与 Stage-1 难负样本抽取 8 维特征，标准化后训练并导出权重与超参至 data/ranker_weights.json
"""
import json
import os
import re
import sys
import time
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import psycopg2
import scipy.sparse as sp
from psycopg2.extras import execute_values
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.preprocessing import StandardScaler, normalize

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config

PAGE_SIZE = 5000
BATCH_SIZE = 1000
TOP_K = 20
CANDIDATE_POOL = 80
SCORE_DECIMALS = 4

# 交互与相似度超参
POSITIVE_RATING = 4.0
POSITIVE_THRESHOLD = 3.5
MIN_CO_USERS = 2
SHRINK_LAMBDA = 3.0
HISTORY_WINDOW = 15
SHORT_WINDOW = 3
TIME_DECAY = 0.95
SHORT_HALF_LIFE_DAYS = 14.0
LONG_HALF_LIFE_DAYS = 180.0
SHORT_TERM_WEIGHT = 0.65
LONG_TERM_WEIGHT = 0.35

# 内容与协同融合权重
W_TFIDF = 0.70
W_SEM = 0.30
W_IUF = 0.50
W_SWING = 0.25
W_LATENT_CF = 0.25
LATENT_CF_MIN_COS = 0.28
W_CF_MAX = 0.65
CF_CONF_BETA = 8.0

# 线上排序与多样性超参
MMR_LAMBDA = 0.78
EXPLORATION_RATE = 0.15

RANKER_JSON_PATH = os.path.join(config.DATA_DIR, "ranker_weights.json")

FEATURE_NAMES = [
    "recall_score",
    "hot_score_norm",
    "rating_conf",
    "price_affinity",
    "cat_affinity",
    "brand_affinity",
    "short_term_match",
    "is_cf_backed",
]

# canonical_title 规格剥离正则
_BRACKET_RE = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_PACK_OF_RE = re.compile(r"\b(?:pack|set|box|lot|case|bundle)\s+of\s+\d+\b", re.IGNORECASE)
_UNIT_SPEC_RE = re.compile(
    r"\b\d+(?:\.\d+)?\s*(?:fl\.?\s*oz|oz|ml|l|g|kg|mg|lb|lbs|count|ct|pcs|pc|pieces?|packs?|pk|bottles?|jars?|tubes?|sticks?|sheets?|pairs?|inch|in|cm|mm)\b",
    re.IGNORECASE,
)
_DIM_RE = re.compile(r"\b\d+(?:\.\d+)?\s*[x×]\s*\d+(?:\.\d+)?\b", re.IGNORECASE)
_HASH_NUM_RE = re.compile(r"(?:#|no\.?\s*)\d+\b", re.IGNORECASE)
_PURE_NUM_RE = re.compile(r"\b\d+(?:\.\d+)?\b")
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\u4e00-\u9fff]+")


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def extract_canonical_title(title: Optional[str]) -> str:
    """剥离包装件数、容量单位、括弧规格及纯数字，用于识别同款多规格商品。"""
    if not title:
        return ""
    raw = " ".join(str(title).lower().split())
    s = _BRACKET_RE.sub(" ", raw)
    s = _PACK_OF_RE.sub(" ", s)
    s = _UNIT_SPEC_RE.sub(" ", s)
    s = _DIM_RE.sub(" ", s)
    s = _HASH_NUM_RE.sub(" ", s)
    s = _PURE_NUM_RE.sub(" ", s)
    s = _NON_ALNUM_RE.sub(" ", s)
    s = " ".join(s.split())
    return s if len(s) >= 3 else raw


def _tags_to_str(val) -> str:
    if isinstance(val, (list, tuple)):
        return " ".join(str(x) for x in val if x)
    if val is None or (isinstance(val, float) and np.isnan(val)):
        return ""
    s = str(val).strip()
    if s.startswith("{") and s.endswith("}"):
        s = s[1:-1].replace(",", " ")
    return s


# ----------------------------------------------------------------------------
# 数据读取
# ----------------------------------------------------------------------------
def load_products(conn) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(
            "SELECT column_name FROM information_schema.columns WHERE table_name = 'products'"
        )
        cols = {r[0] for r in cur.fetchall()}

    brand_expr = "COALESCE(brand, '') AS brand" if "brand" in cols else "'' AS brand"
    tags_expr = "COALESCE(tags, '{}') AS tags" if "tags" in cols else "'{}'::text[] AS tags"
    df = pd.read_sql_query(
        f"SELECT item_id, title, category, sub_category, description, {brand_expr}, {tags_expr}, "
        "price::float8 AS price, avg_rating::float8 AS avg_rating, rating_num, "
        "hot_score::float8 AS hot_score "
        "FROM products ORDER BY item_id",
        conn,
    )
    df["brand"] = df["brand"].fillna("").astype(str)
    df["tags_str"] = df["tags"].map(_tags_to_str)
    log(f"读取 products: {len(df)} 条 (brand 非空: {int((df['brand'] != '').sum())}, tags 非空: {int((df['tags_str'] != '').sum())})")
    return df


def load_interactions(conn) -> pd.DataFrame:
    df = pd.read_sql_query(
        "SELECT user_id, item_id, rating::float8 AS rating, timestamp "
        "FROM interactions WHERE user_id <> %s",
        conn,
        params=(config.COLD_START_USER_ID,),
    )
    log(f"读取 interactions: {len(df)} 条")
    return df


# ----------------------------------------------------------------------------
# 算法1：贝叶斯加权热门得分
# ----------------------------------------------------------------------------
def compute_hot_score(conn, products: pd.DataFrame) -> pd.Series:
    t0 = time.time()
    R = products["avg_rating"].fillna(0.0).to_numpy(dtype=np.float64)
    v = products["rating_num"].fillna(0).to_numpy(dtype=np.float64)
    C = float(np.mean(R))
    m = float(np.quantile(v, 0.8))
    if m <= 0:
        m = 5.0
    W = np.round(v / (v + m) * R + m / (v + m) * C, 4)
    products["hot_score"] = W
    log(f"hot_score 参数: C={C:.4f}, m={m:.1f}; 得分范围 [{W.min():.4f}, {W.max():.4f}]")

    rows = list(zip(products["item_id"].tolist(), W.tolist()))
    with conn.cursor() as cur:
        execute_values(
            cur,
            "UPDATE products AS p SET hot_score = v.hot_score "
            "FROM (VALUES %s) AS v(item_id, hot_score) WHERE p.item_id = v.item_id",
            rows, template="(%s, %s::numeric)", page_size=PAGE_SIZE,
        )
    conn.commit()
    log(f"hot_score 已批量回写 {len(rows)} 条，耗时 {time.time() - t0:.1f}s")
    return pd.Series(W, index=products["item_id"])


# ----------------------------------------------------------------------------
# 算法2：字段加权 TF-IDF + 轻量稠密语义向量 E_sem
# ----------------------------------------------------------------------------
def build_content_features(products: pd.DataFrame) -> Tuple[sp.csr_matrix, np.ndarray]:
    """
    返回:
      X_word : (N, <=35000) 字段加权并 L2 归一化的稀疏 TF-IDF 矩阵
      E_sem  : (N, 128) Word+Char-ngram 拼接经 TruncatedSVD 降维并 L2 归一化的稠密语义矩阵
    """
    t0 = time.time()
    title_s = products["title"].fillna("").astype(str).str.lower()
    brand_s = products["brand"].fillna("").astype(str).str.lower()
    sub_s = products["sub_category"].fillna("").astype(str).str.lower()
    tags_s = products["tags_str"].fillna("").astype(str).str.lower()
    desc_s = products["description"].fillna("").astype(str).str.lower()

    combined = title_s + " " + brand_s + " " + sub_s + " " + tags_s + " " + desc_s
    vec_word = TfidfVectorizer(
        stop_words="english",
        max_features=35000,
        min_df=2,
        ngram_range=(1, 2),
        sublinear_tf=True,
        norm=None,
        dtype=np.float32,
    )
    vec_word.fit(combined)
    X_word = (
        3.0 * vec_word.transform(title_s)
        + 2.5 * vec_word.transform(brand_s)
        + 2.0 * vec_word.transform(sub_s)
        + 2.0 * vec_word.transform(tags_s)
        + 0.6 * vec_word.transform(desc_s)
    )
    X_word = normalize(X_word, norm="l2", axis=1).tocsr().astype(np.float32)

    t_char = time.time()
    char_text = (title_s + " " + brand_s + " " + sub_s + " " + tags_s).str.strip()
    vec_char = TfidfVectorizer(
        analyzer="char_wb",
        ngram_range=(3, 5),
        max_features=20000,
        min_df=3,
        sublinear_tf=True,
        dtype=np.float32,
    )
    X_char = vec_char.fit_transform(char_text).tocsr()

    X_concat = sp.hstack([X_word, X_char], format="csr")
    svd_sem = TruncatedSVD(n_components=128, random_state=42)
    E_sem = normalize(svd_sem.fit_transform(X_concat), norm="l2", axis=1).astype(np.float32)
    log(
        f"内容特征完成: X_word={X_word.shape} (nnz={X_word.nnz}), "
        f"X_char={X_char.shape}, E_sem={E_sem.shape}, 耗时 {time.time() - t0:.1f}s (SVD {time.time() - t_char:.1f}s)"
    )
    return X_word, E_sem


# ----------------------------------------------------------------------------
# 算法2：协同过滤组件 (ItemCF-IUF + Swing + 多跳潜在协同 SVD)
# ----------------------------------------------------------------------------
def build_cf_components(n_items: int, pos_item_idx: np.ndarray, pos_user_ids: pd.Series) -> dict:
    """
    基于正反馈交互 (item_idx, user_id) 构建训练态/全量态协同过滤组件：
      - item_deg   : (n_items,) 正反馈次数 d_i
      - B_bin      : (n_items, n_multi_u) 0/1 稀疏矩阵（用于精确统计 n_co）
      - B_iuf_norm : (n_items, n_multi_u) IUF 加权并按全量正反馈 L2 归一化矩阵
      - S_swing    : (n_items, n_items) 稀疏 Swing 相似度矩阵
      - E_cf       : (n_items, 64) 活跃物品 (deg>=3) 多跳潜在协同 SVD 向量（其余行全 0）
    """
    t0 = time.time()
    item_deg = np.bincount(pos_item_idx, minlength=n_items).astype(np.float32)

    u_series = pd.Series(pos_user_ids.to_numpy())
    u_counts = u_series.value_counts()
    u_deg_arr = u_series.map(u_counts).to_numpy(dtype=np.float32)
    w_u_edge = 1.0 / np.log1p(u_deg_arr)

    # 每个物品的总 IUF 权重平方和（包含仅有 1 条正反馈的用户，保证余弦分母准确）
    item_iuf_norm2 = np.bincount(pos_item_idx, weights=w_u_edge, minlength=n_items).astype(np.float32)
    inv_iuf_norm = np.zeros(n_items, dtype=np.float32)
    nz_iuf = item_iuf_norm2 > 0
    inv_iuf_norm[nz_iuf] = 1.0 / np.sqrt(item_iuf_norm2[nz_iuf])

    # 仅保留 >=2 条正反馈的用户构造物品共现矩阵
    multi_users = u_counts[u_counts >= 2].index
    multi_mask = u_series.isin(multi_users).to_numpy()
    m_items = pos_item_idx[multi_mask]
    m_users_raw = u_series.to_numpy()[multi_mask]
    m_w_sqrt = np.sqrt(w_u_edge[multi_mask]).astype(np.float32)

    u_idx_map = pd.Series(np.arange(len(multi_users), dtype=np.int32), index=multi_users)
    m_u_idx = pd.Series(m_users_raw).map(u_idx_map).to_numpy()

    n_mu = len(multi_users)
    B_bin = sp.csr_matrix(
        (np.ones(len(m_items), dtype=np.float32), (m_items, m_u_idx)),
        shape=(n_items, n_mu),
        dtype=np.float32,
    )
    B_iuf = sp.csr_matrix(
        (m_w_sqrt, (m_items, m_u_idx)),
        shape=(n_items, n_mu),
        dtype=np.float32,
    )
    B_iuf_norm = (sp.diags(inv_iuf_norm) @ B_iuf).tocsr()

    # Swing 相似度：识别共享 >= 2 个正反馈商品的用户对 (u, v)
    t_sw = time.time()
    U_csr = B_bin.T.tocsr()
    C_uu = (U_csr @ U_csr.T).tocoo()
    pair_mask = (C_uu.row < C_uu.col) & (C_uu.data >= 2)
    sw_r, sw_c, sw_v = [], [], []
    for u_i, v_i, c_cnt in zip(C_uu.row[pair_mask], C_uu.col[pair_mask], C_uu.data[pair_mask]):
        common = U_csr.getrow(int(u_i)).multiply(U_csr.getrow(int(v_i))).indices
        m_len = len(common)
        if m_len < 2:
            continue
        w_uv = 1.0 / (1.0 + float(c_cnt))
        for a in range(m_len):
            ia = int(common[a])
            for b in range(a + 1, m_len):
                ib = int(common[b])
                sw_r.append(ia); sw_c.append(ib); sw_v.append(w_uv)
                sw_r.append(ib); sw_c.append(ia); sw_v.append(w_uv)

    if sw_v:
        S_swing = sp.csr_matrix(
            (np.asarray(sw_v, dtype=np.float32), (sw_r, sw_c)),
            shape=(n_items, n_items),
            dtype=np.float32,
        )
        S_swing.sum_duplicates()
        # 有界非线性收缩映射到 (0, 1)
        S_swing.data = S_swing.data / (S_swing.data + 0.5)
    else:
        S_swing = sp.csr_matrix((n_items, n_items), dtype=np.float32)

    # 多跳潜在协同 SVD：在度 >= 3 的活跃物品 x 多交互用户子矩阵上做 64 维 SVD
    t_svd = time.time()
    E_cf = np.zeros((n_items, 64), dtype=np.float32)
    active_items = np.where(item_deg >= 3)[0]
    if len(active_items) >= 128 and n_mu >= 64:
        B_sub = B_iuf[active_items]
        row_nnz = np.diff(B_sub.indptr) > 0
        sub_items = active_items[row_nnz]
        if len(sub_items) >= 128:
            B_act = B_iuf[sub_items]
            # 过滤在活跃子图上有边的用户列以加速 SVD
            col_mask = np.asarray(B_act.sum(axis=0)).ravel() > 0
            B_act = B_act[:, col_mask]
            n_comp = min(64, B_act.shape[0] - 1, B_act.shape[1] - 1)
            if n_comp >= 8:
                svd_cf = TruncatedSVD(n_components=n_comp, random_state=42)
                Z_sub = normalize(svd_cf.fit_transform(B_act), norm="l2", axis=1).astype(np.float32)
                E_cf[sub_items, :n_comp] = Z_sub

    has_cf_svd = (np.abs(E_cf).sum(axis=1) > 0)
    log(
        f"CF 矩阵完成: 正反馈>=2用户 {n_mu}, 有正反馈商品 {int((item_deg > 0).sum())}, "
        f"Swing 非零对 {S_swing.nnz}, 潜在协同 SVD 覆盖 {int(has_cf_svd.sum())} 件商品, "
        f"耗时 {time.time() - t0:.1f}s (Swing {time.time() - t_sw:.2f}s, SVD {time.time() - t_svd:.2f}s)"
    )
    return {
        "item_deg": item_deg,
        "B_bin": B_bin,
        "B_iuf_norm": B_iuf_norm,
        "S_swing": S_swing,
        "E_cf": E_cf,
        "has_cf_svd": has_cf_svd,
    }


def compute_batch_cf_matrix(
    cf_comp: dict,
    row_indices: np.ndarray,
    n_items: int,
    w_iuf: float = W_IUF,
    w_swing: float = W_SWING,
    w_latent: float = W_LATENT_CF,
) -> Tuple[sp.csr_matrix, np.ndarray]:
    """
    对给定行索引 batch 计算稀疏协同过滤相似度矩阵 S_cf (bsz x n_items) 及每行是否有 CF 信号掩码。
    """
    bsz = len(row_indices)
    B_bin = cf_comp["B_bin"]
    B_iuf_norm = cf_comp["B_iuf_norm"]
    S_swing = cf_comp["S_swing"]
    E_cf = cf_comp["E_cf"]
    has_cf_svd = cf_comp["has_cf_svd"]

    # 1. ItemCF-IUF + 共同用户数收缩
    co_mat = (B_bin[row_indices] @ B_bin.T).tocsr()
    iuf_mat = (B_iuf_norm[row_indices] @ B_iuf_norm.T).tocoo()

    if iuf_mat.nnz:
        # 从 co_mat 查询精确共同用户数 n_co
        n_co = np.asarray(co_mat[iuf_mat.row, iuf_mat.col]).ravel()
        row_glob = row_indices[iuf_mat.row]
        keep = (n_co >= MIN_CO_USERS) & (row_glob != iuf_mat.col)
        r = iuf_mat.row[keep]
        c = iuf_mat.col[keep]
        vals = (iuf_mat.data[keep] * (n_co[keep] / (n_co[keep] + SHRINK_LAMBDA))).astype(np.float32)
        S_iuf_batch = sp.csr_matrix((vals, (r, c)), shape=(bsz, n_items), dtype=np.float32)
    else:
        S_iuf_batch = sp.csr_matrix((bsz, n_items), dtype=np.float32)

    # 2. Swing 批次切片（去掉自身）
    S_sw_batch = S_swing[row_indices].tocoo()
    if S_sw_batch.nnz:
        keep_sw = row_indices[S_sw_batch.row] != S_sw_batch.col
        S_sw_clean = sp.csr_matrix(
            (S_sw_batch.data[keep_sw], (S_sw_batch.row[keep_sw], S_sw_batch.col[keep_sw])),
            shape=(bsz, n_items),
            dtype=np.float32,
        )
    else:
        S_sw_clean = sp.csr_matrix((bsz, n_items), dtype=np.float32)

    # 3. 多跳潜在协同 SVD 相似度（仅对有 SVD 向量的行和列计算，保留 Top-50 阈值 >= LATENT_CF_MIN_COS）
    batch_svd_mask = has_cf_svd[row_indices]
    if w_latent > 0 and batch_svd_mask.any():
        active_cols = np.where(has_cf_svd)[0]
        E_act = E_cf[active_cols]
        local_rows = np.where(batch_svd_mask)[0]
        glob_rows = row_indices[local_rows]
        Z_sub = E_cf[glob_rows] @ E_act.T  # (n_active_in_batch, n_active_items)
        # 剔除自身
        col_pos = np.searchsorted(active_cols, glob_rows)
        Z_sub[np.arange(len(local_rows)), col_pos] = 0.0
        # 保留 Top-40 且相似度 >= LATENT_CF_MIN_COS，避免稠密噪声
        k_svd = min(40, Z_sub.shape[1])
        top_c, top_v = topk_rows(Z_sub, k_svd)
        valid = top_v >= LATENT_CF_MIN_COS
        rr = np.repeat(local_rows, k_svd)[valid.ravel()]
        cc = active_cols[top_c.ravel()][valid.ravel()]
        vv = top_v.ravel()[valid.ravel()].astype(np.float32)
        S_lat_batch = sp.csr_matrix((vv, (rr, cc)), shape=(bsz, n_items), dtype=np.float32)
    else:
        S_lat_batch = sp.csr_matrix((bsz, n_items), dtype=np.float32)

    S_cf_batch = (w_iuf * S_iuf_batch + w_swing * S_sw_clean + w_latent * S_lat_batch).tocsr()
    row_has_cf = np.diff(S_cf_batch.indptr) > 0
    return S_cf_batch, row_has_cf


# ----------------------------------------------------------------------------
# Top-K 工具与写入 item_similarity（含同款规格变体去重）
# ----------------------------------------------------------------------------
def topk_rows(scores: np.ndarray, k: int) -> Tuple[np.ndarray, np.ndarray]:
    n_cols = scores.shape[1]
    k = min(k, n_cols)
    part = np.argpartition(-scores, k - 1, axis=1)[:, :k]
    part_val = np.take_along_axis(scores, part, axis=1)
    order = np.argsort(-part_val, axis=1)
    return np.take_along_axis(part, order, axis=1), np.take_along_axis(part_val, order, axis=1)


def compute_and_write_similarity(
    conn,
    products: pd.DataFrame,
    X_word: sp.csr_matrix,
    E_sem: np.ndarray,
    cf_comp: dict,
):
    item_ids = np.array(products["item_id"].tolist(), dtype=object)
    canonical_titles = [extract_canonical_title(t) for t in products["title"].tolist()]
    n = len(item_ids)
    X_word_T = X_word.T.tocsr()
    E_sem_T = E_sem.T
    item_deg = cf_comp["item_deg"]

    with conn.cursor() as cur:
        cur.execute("TRUNCATE item_similarity")
    conn.commit()

    stats = {"items_written": 0, "neighbors": 0, "cf_items": 0, "dedup_dropped": 0}
    t0 = time.time()
    n_batches = (n + BATCH_SIZE - 1) // BATCH_SIZE

    for b, start in enumerate(range(0, n, BATCH_SIZE)):
        end = min(start + BATCH_SIZE, n)
        bsz = end - start
        glob = np.arange(start, end, dtype=np.int32)
        local = np.arange(bsz, dtype=np.int32)

        # ---- 1. 内容相似度：字段加权 Word TF-IDF + 128d 语义 SVD ----
        S = (X_word[start:end] @ X_word_T).toarray()
        S *= W_TFIDF
        S_sem = E_sem[start:end] @ E_sem_T
        np.maximum(S_sem, 0.0, out=S_sem)
        S += W_SEM * S_sem
        del S_sem
        S[local, glob] = 0.0

        # ---- 2. 协同过滤相似度（稀疏）：IUF + Swing + Latent SVD ----
        S_cf_batch, row_has_cf = compute_batch_cf_matrix(cf_comp, glob, n)

        # ---- 3. 置信度自适应动态融合 ----
        if row_has_cf.any():
            cf_rows = np.where(row_has_cf)[0]
            d_rows = item_deg[glob[cf_rows]]
            alphas = (d_rows / (d_rows + CF_CONF_BETA)) * W_CF_MAX
            S[cf_rows] *= (1.0 - alphas)[:, None]

            cf_coo = S_cf_batch.tocoo()
            cf_alpha_edges = (item_deg[glob[cf_coo.row]] / (item_deg[glob[cf_coo.row]] + CF_CONF_BETA)) * W_CF_MAX
            S[cf_coo.row, cf_coo.col] += cf_alpha_edges.astype(np.float32) * cf_coo.data
            stats["cf_items"] += len(cf_rows)

        # ---- 4. Top-CANDIDATE_POOL 后按 canonical_title 去重保留 Top-20 ----
        idx, val = topk_rows(S, CANDIDATE_POOL)
        records = []
        for i in range(bsz):
            row_idx = idx[i]
            row_val = val[i]
            sims = []
            seen_canon = set()
            for j, sc in zip(row_idx, row_val):
                if sc <= 0:
                    break
                ct = canonical_titles[int(j)]
                if ct in seen_canon:
                    stats["dedup_dropped"] += 1
                    continue
                seen_canon.add(ct)
                sims.append({"item_id": item_ids[int(j)], "score": round(float(sc), SCORE_DECIMALS)})
                if len(sims) >= TOP_K:
                    break
            if sims:
                records.append((item_ids[start + i], json.dumps(sims, ensure_ascii=False)))
                stats["neighbors"] += len(sims)

        if records:
            with conn.cursor() as cur:
                execute_values(
                    cur, "INSERT INTO item_similarity (item_id, similar_items) VALUES %s",
                    records, template="(%s, %s::jsonb)", page_size=PAGE_SIZE,
                )
            conn.commit()
            stats["items_written"] += len(records)

        del S
        if (b + 1) % 20 == 0 or b + 1 == n_batches:
            el = time.time() - t0
            log(
                f"  相似度批次 {b + 1}/{n_batches}，已写入 {stats['items_written']} 条，"
                f"变体去重过滤 {stats['dedup_dropped']} 次，"
                f"耗时 {el:.0f}s，预计剩余 {el / (b + 1) * (n_batches - b - 1):.0f}s"
            )

    log(
        f"相似度计算完成：覆盖 {stats['items_written']}/{n} ({stats['items_written'] / n:.1%})，"
        f"平均邻居 {stats['neighbors'] / max(stats['items_written'], 1):.2f}，"
        f"含 CF 信号商品 {stats['cf_items']} ({stats['cf_items'] / n:.1%})，"
        f"总耗时 {time.time() - t0:.1f}s"
    )


# ----------------------------------------------------------------------------
# 算法3：时间衰减、8维精排特征抽取与 LogisticRegression 训练
# ----------------------------------------------------------------------------
def compute_history_decay_weights(timestamps: np.ndarray, decay_base: float = TIME_DECAY) -> np.ndarray:
    """
    真实时间差双指数衰减（短期半衰期 14 天权重 0.65 + 长期半衰期 180 天权重 0.35）；
    若多条交互时间戳几乎相同（跨度 <= 1 小时），平滑退化为序列衰减 decay_base^idx。
    timestamps 需按降序排列（最新一条在索引 0）。
    """
    n = len(timestamps)
    if n == 0:
        return np.array([], dtype=np.float64)
    ts_sec = timestamps.astype(np.float64)
    if ts_sec[0] > 1e11:  # 毫秒转秒
        ts_sec = ts_sec / 1000.0
    span = float(ts_sec[0] - ts_sec[-1])
    if span <= 3600.0:
        return np.power(decay_base, np.arange(n, dtype=np.float64))
    dt_days = np.maximum(0.0, (ts_sec[0] - ts_sec) / 86400.0)
    short_w = np.exp(-math_ln2() * dt_days / SHORT_HALF_LIFE_DAYS)
    long_w = np.exp(-math_ln2() * dt_days / LONG_HALF_LIFE_DAYS)
    return SHORT_TERM_WEIGHT * short_w + LONG_TERM_WEIGHT * long_w


def math_ln2() -> float:
    return 0.6931471805599453


def extract_user_profile(
    hist_items: List[int],
    hist_ratings: List[float],
    hist_ts: np.ndarray,
    item_meta: dict,
) -> dict:
    """构建用户画像（价格中位数、子分类分布、品牌分布、时间衰减权重）。"""
    decays = compute_history_decay_weights(hist_ts)
    ratings_arr = np.asarray(hist_ratings, dtype=np.float64)
    weights = (ratings_arr / 5.0) * decays

    prices = item_meta["price"]
    sub_cats = item_meta["sub_cat"]
    brands = item_meta["brand"]

    valid_prices = [float(prices[it]) for it in hist_items if prices[it] > 0]
    med_price = float(np.median(valid_prices)) if valid_prices else 0.0

    cat_weights: Dict[str, float] = {}
    brand_weights: Dict[str, float] = {}
    total_w = float(np.sum(weights)) + 1e-8
    for it, w in zip(hist_items, weights):
        sc = sub_cats[it]
        if sc:
            cat_weights[sc] = cat_weights.get(sc, 0.0) + float(w)
        br = brands[it]
        if br:
            brand_weights[br] = brand_weights.get(br, 0.0) + float(w)

    for k in list(cat_weights):
        cat_weights[k] /= total_w
    for k in list(brand_weights):
        brand_weights[k] /= total_w

    return {
        "weights": weights,
        "med_price": med_price,
        "cat_weights": cat_weights,
        "brand_weights": brand_weights,
    }


def stage1_recall_for_user(
    hist_items: List[int],
    hist_weights: np.ndarray,
    interacted_set: set,
    sim_dict: Dict[int, List[Tuple[int, float]]],
    hot_order: np.ndarray,
    top_n: int = 80,
) -> Tuple[List[int], Dict[int, float], Dict[int, float]]:
    """
    Stage-1 多路召回候选生成（返回 Top-N 候选、总 recall_score、短期 3 条匹配分）。
    """
    recall_scores: Dict[int, float] = {}
    short_scores: Dict[int, float] = {}

    for idx, (it, w) in enumerate(zip(hist_items, hist_weights)):
        neighbors = sim_dict.get(it)
        if not neighbors:
            continue
        is_short = idx < SHORT_WINDOW
        short_dec = 0.8 ** idx if is_short else 0.0
        for cand, sim_sc in neighbors:
            if cand in interacted_set:
                continue
            contrib = float(w) * float(sim_sc)
            recall_scores[cand] = recall_scores.get(cand, 0.0) + contrib
            if is_short:
                short_scores[cand] = short_scores.get(cand, 0.0) + float(sim_sc) * short_dec

    ordered = [c for c, _ in sorted(recall_scores.items(), key=lambda kv: kv[1], reverse=True)[:top_n]]
    if len(ordered) < top_n:
        seen = interacted_set | set(ordered)
        for h_idx in hot_order:
            hi = int(h_idx)
            if hi not in seen:
                ordered.append(hi)
                seen.add(hi)
                if len(ordered) >= top_n:
                    break
    return ordered, recall_scores, short_scores


def build_candidate_feature_matrix(
    candidates: List[int],
    recall_scores: Dict[int, float],
    short_scores: Dict[int, float],
    profile: dict,
    item_meta: dict,
    cf_backed_mask: np.ndarray,
) -> np.ndarray:
    """为候选列表抽取 8 维精排特征矩阵 (len(candidates), 8)。"""
    n = len(candidates)
    feats = np.zeros((n, 8), dtype=np.float64)
    hot_norm = item_meta["hot_norm"]
    rating_conf = item_meta["rating_conf"]
    prices = item_meta["price"]
    sub_cats = item_meta["sub_cat"]
    brands = item_meta["brand"]

    med_p = profile["med_price"]
    cat_w = profile["cat_weights"]
    brand_w = profile["brand_weights"]
    log_med_p = np.log1p(med_p) if med_p > 0 else 0.0

    for idx, c in enumerate(candidates):
        rec_sc = recall_scores.get(c, 0.0)
        sh_sc = short_scores.get(c, 0.0)
        p_val = prices[c]
        if med_p > 0 and p_val > 0:
            p_aff = float(np.exp(-abs(np.log1p(p_val) - log_med_p)))
        else:
            p_aff = 0.5
        sc = sub_cats[c]
        br = brands[c]
        feats[idx, 0] = rec_sc
        feats[idx, 1] = hot_norm[c]
        feats[idx, 2] = rating_conf[c]
        feats[idx, 3] = p_aff
        feats[idx, 4] = cat_w.get(sc, 0.0) if sc else 0.0
        feats[idx, 5] = brand_w.get(br, 0.0) if br else 0.0
        feats[idx, 6] = sh_sc
        feats[idx, 7] = 1.0 if cf_backed_mask[c] else 0.0
    return feats


def build_item_meta(products: pd.DataFrame) -> dict:
    hot = products["hot_score"].fillna(0.0).to_numpy(dtype=np.float64)
    avg_r = products["avg_rating"].fillna(0.0).to_numpy(dtype=np.float64)
    r_num = products["rating_num"].fillna(0.0).to_numpy(dtype=np.float64)
    price = products["price"].fillna(0.0).to_numpy(dtype=np.float64)
    return {
        "hot_norm": np.clip(hot / 5.0, 0.0, 1.0),
        "rating_conf": np.clip((avg_r / 5.0) * (r_num / (r_num + 10.0)), 0.0, 1.0),
        "price": price,
        "sub_cat": products["sub_category"].fillna("").astype(str).tolist(),
        "brand": products["brand"].fillna("").astype(str).tolist(),
        "canonical": [extract_canonical_title(t) for t in products["title"].tolist()],
    }


def train_logistic_ranker(
    train_inter: pd.DataFrame,
    products: pd.DataFrame,
    sim_dict: Dict[int, List[Tuple[int, float]]],
    hot_order: np.ndarray,
    cf_backed_mask: np.ndarray,
    item_meta: dict,
    seed: int = 42,
    max_users: int = 12000,
    n_neg_per_pos: int = 5,
) -> dict:
    """
    基于训练集正样本（留出每名训练用户最新一条正反馈作为目标）与 Stage-1 难负样本，
    抽取 8 维特征并用 StandardScaler + LogisticRegression 训练二阶段精排模型。
    """
    t0 = time.time()
    rng = np.random.default_rng(seed)
    pos = train_inter[train_inter["rating"] >= POSITIVE_RATING].sort_values(
        ["user_id", "timestamp", "item_idx"], ascending=[True, True, True]
    )
    u_counts = pos.groupby("user_id").size()
    elig_users = u_counts[u_counts >= 2].index.to_numpy()
    if len(elig_users) > max_users:
        elig_users = rng.choice(elig_users, size=max_users, replace=False)

    pos_sub = pos[pos["user_id"].isin(set(elig_users.tolist()))]
    last_rows = pos_sub.groupby("user_id", sort=False).tail(1)
    target_map = dict(zip(last_rows["user_id"], zip(last_rows["item_idx"].astype(int), last_rows["timestamp"].astype(np.int64))))

    # 构造训练用户历史（剔除 target_item 及之后的交互）
    train_sub = train_inter[train_inter["user_id"].isin(set(elig_users.tolist()))].sort_values(
        ["user_id", "timestamp"], ascending=[True, False]
    )

    X_rows, y_rows = [], []
    n_pos_kept = 0
    for uid, grp in train_sub.groupby("user_id", sort=False):
        t_item, t_ts = target_map[uid]
        hist_df = grp[(grp["item_idx"] != t_item) & (grp["timestamp"] <= t_ts)]
        all_inter = set(hist_df["item_idx"].astype(int).tolist())
        pos_hist = hist_df[hist_df["rating"] >= POSITIVE_THRESHOLD].head(HISTORY_WINDOW)
        if pos_hist.empty:
            continue
        hist_items = pos_hist["item_idx"].astype(int).tolist()
        hist_ratings = pos_hist["rating"].astype(float).tolist()
        hist_ts = pos_hist["timestamp"].to_numpy(dtype=np.int64)

        profile = extract_user_profile(hist_items, hist_ratings, hist_ts, item_meta)
        cands, rec_sc, sh_sc = stage1_recall_for_user(
            hist_items, profile["weights"], all_inter, sim_dict, hot_order, top_n=80
        )
        if t_item not in cands:
            continue

        neg_pool = [c for c in cands if c != t_item]
        if not neg_pool:
            continue
        k_neg = min(n_neg_per_pos, len(neg_pool))
        neg_samples = rng.choice(neg_pool, size=k_neg, replace=False).tolist()
        sample_cands = [t_item] + neg_samples
        sample_labels = [1] + [0] * k_neg

        feat_mat = build_candidate_feature_matrix(
            sample_cands, rec_sc, sh_sc, profile, item_meta, cf_backed_mask
        )
        X_rows.append(feat_mat)
        y_rows.extend(sample_labels)
        n_pos_kept += 1

    if n_pos_kept < 20:
        # 极小规模兜底权重（正常全量下约 1500+ 正样本）
        default_w = [1.20, 0.35, 0.25, 0.30, 0.45, 0.40, 0.55, 0.25]
        return {
            "scaler": {"mean": [0.0] * 8, "scale": [1.0] * 8},
            "weights": default_w,
            "intercept": -1.5,
            "feature_weights": dict(zip(FEATURE_NAMES, default_w)),
            "training_stats": {"n_samples": 0, "n_pos": 0, "n_neg": 0, "train_auc": 0.5},
        }

    X = np.vstack(X_rows)
    y = np.asarray(y_rows, dtype=np.int32)
    scaler = StandardScaler()
    X_std = scaler.fit_transform(X)

    clf = LogisticRegression(C=1.0, max_iter=500, random_state=seed)
    clf.fit(X_std, y)
    probs = clf.predict_proba(X_std)[:, 1]
    auc = float(roc_auc_score(y, probs))

    weights = [round(float(w), 6) for w in clf.coef_[0]]
    means = [round(float(m), 6) for m in scaler.mean_]
    scales = [round(float(s if s > 1e-8 else 1.0), 6) for s in scaler.scale_]
    intercept = round(float(clf.intercept_[0]), 6)

    log(
        f"精排 LogisticRegression 训练完成: {len(y)} 样本 (正样本 {n_pos_kept}), "
        f"Train AUC={auc:.4f}, 耗时 {time.time() - t0:.1f}s"
    )
    return {
        "scaler": {"mean": means, "scale": scales},
        "weights": weights,
        "intercept": intercept,
        "feature_weights": dict(zip(FEATURE_NAMES, weights)),
        "training_stats": {
            "n_samples": int(len(y)),
            "n_pos": int(n_pos_kept),
            "n_neg": int(len(y) - n_pos_kept),
            "train_auc": round(auc, 4),
        },
    }


def score_stage2_candidates(feat_mat: np.ndarray, ranker_model: dict) -> np.ndarray:
    """使用标准化参数与线性/logistic 权重对 Stage-1 候选打分。"""
    mean = np.asarray(ranker_model["scaler"]["mean"], dtype=np.float64)
    scale = np.asarray(ranker_model["scaler"]["scale"], dtype=np.float64)
    weights = np.asarray(ranker_model["weights"], dtype=np.float64)
    intercept = float(ranker_model.get("intercept", 0.0))
    z = ((feat_mat - mean) / np.where(scale > 1e-8, scale, 1.0)) @ weights + intercept
    # 单调映射到 (0, 1)
    return 1.0 / (1.0 + np.exp(-np.clip(z, -20.0, 20.0)))


def mmr_rerank(
    candidates: List[int],
    rel_scores: np.ndarray,
    item_meta: dict,
    X_content: Optional[sp.csr_matrix] = None,
    k: int = 20,
    mmr_lambda: float = MMR_LAMBDA,
) -> List[int]:
    """
    MMR 多样性重排 + 同款规格去重 + 品牌/子分类轻度打散。
    """
    if not candidates:
        return []
    canon_list = item_meta["canonical"]
    brands = item_meta["brand"]
    cats = item_meta["sub_cat"]

    # 对候选内部做 min-max 归一化使相关性与相似度在同一尺度
    s_min, s_max = float(rel_scores.min()), float(rel_scores.max())
    norm_rel = (rel_scores - s_min) / (s_max - s_min + 1e-8)

    # 预计算候选子矩阵内容余弦相似度，加速贪心 MMR
    cand_arr = np.asarray(candidates, dtype=np.int32)
    sim_mat = None
    if X_content is not None:
        X_sub = X_content[cand_arr]
        sim_mat = (X_sub @ X_sub.T).toarray()

    selected_pos: List[int] = []
    selected_items: List[int] = []
    seen_canon = set()
    brand_counts: Dict[str, int] = {}
    cat_counts: Dict[str, int] = {}
    remaining = list(range(len(candidates)))

    while remaining and len(selected_items) < k:
        best_pos = None
        best_mmr = -1e9
        for pos in remaining:
            cid = candidates[pos]
            ct = canon_list[cid]
            if ct in seen_canon:
                continue

            if not selected_pos:
                mmr_val = float(norm_rel[pos])
            else:
                if sim_mat is not None:
                    max_sim = float(np.max(sim_mat[pos, selected_pos]))
                else:
                    max_sim = 0.0
                # 品牌与子分类打散惩罚
                br = brands[cid]
                sc = cats[cid]
                div_pen = 0.08 * brand_counts.get(br, 0) + 0.05 * cat_counts.get(sc, 0)
                redundancy = max(max_sim, min(1.0, max_sim * 0.7 + div_pen))
                mmr_val = mmr_lambda * float(norm_rel[pos]) - (1.0 - mmr_lambda) * redundancy

            if mmr_val > best_mmr:
                best_mmr = mmr_val
                best_pos = pos

        if best_pos is None:
            break
        remaining.remove(best_pos)
        cid = candidates[best_pos]
        seen_canon.add(canon_list[cid])
        if brands[cid]:
            brand_counts[brands[cid]] = brand_counts.get(brands[cid], 0) + 1
        if cats[cid]:
            cat_counts[cats[cid]] = cat_counts.get(cats[cid], 0) + 1
        selected_pos.append(best_pos)
        selected_items.append(cid)

    return selected_items


def build_seed_hybrid_dict(
    seed_indices: np.ndarray,
    X_word: sp.csr_matrix,
    E_sem: np.ndarray,
    cf_comp: dict,
    top_k_sim: int = 40,
) -> Dict[int, List[Tuple[int, float]]]:
    """针对指定种子商品集合构建融合相似度邻居字典，供离线精排训练与 LLOO 评测使用。"""
    n_items = X_word.shape[0]
    X_word_T = X_word.T.tocsr()
    E_sem_T = E_sem.T
    item_deg = cf_comp["item_deg"]
    sim_dict: Dict[int, List[Tuple[int, float]]] = {}

    for start in range(0, len(seed_indices), BATCH_SIZE):
        batch_rows = seed_indices[start : start + BATCH_SIZE]
        bsz = len(batch_rows)
        local = np.arange(bsz, dtype=np.int32)

        S = (X_word[batch_rows] @ X_word_T).toarray()
        S *= W_TFIDF
        S_sem = E_sem[batch_rows] @ E_sem_T
        np.maximum(S_sem, 0.0, out=S_sem)
        S += W_SEM * S_sem
        del S_sem
        S[local, batch_rows] = 0.0

        S_cf_batch, row_has_cf = compute_batch_cf_matrix(cf_comp, batch_rows, n_items)
        if row_has_cf.any():
            cf_rows = np.where(row_has_cf)[0]
            d_rows = item_deg[batch_rows[cf_rows]]
            alphas = (d_rows / (d_rows + CF_CONF_BETA)) * W_CF_MAX
            S[cf_rows] *= (1.0 - alphas)[:, None]
            cf_coo = S_cf_batch.tocoo()
            cf_alpha = (item_deg[batch_rows[cf_coo.row]] / (item_deg[batch_rows[cf_coo.row]] + CF_CONF_BETA)) * W_CF_MAX
            S[cf_coo.row, cf_coo.col] += cf_alpha.astype(np.float32) * cf_coo.data

        idx, val = topk_rows(S, top_k_sim)
        for i, g_row in enumerate(batch_rows):
            mask = val[i] > 0
            sim_dict[int(g_row)] = list(zip(idx[i][mask].tolist(), val[i][mask].tolist()))
        del S

    return sim_dict


def export_ranker_weights(
    products: pd.DataFrame,
    inter: pd.DataFrame,
    X_word: sp.csr_matrix,
    E_sem: np.ndarray,
    cf_comp: dict,
    out_path: str = RANKER_JSON_PATH,
) -> dict:
    item_to_idx = pd.Series(np.arange(len(products), dtype=np.int32), index=products["item_id"])
    inter_valid = inter[inter["item_id"].isin(item_to_idx.index)].copy()
    inter_valid["item_idx"] = inter_valid["item_id"].map(item_to_idx).to_numpy(dtype=np.int32)

    # 抽样训练用户涉及的唯一种子，快速构建相似度词典训练精排权重
    pos_inter = inter_valid[inter_valid["rating"] >= POSITIVE_RATING]
    u_cnt = pos_inter["user_id"].value_counts()
    elig_u = u_cnt[u_cnt >= 2].index.to_numpy()
    rng = np.random.default_rng(42)
    if len(elig_u) > 10000:
        elig_u = rng.choice(elig_u, size=10000, replace=False)

    sub_inter = inter_valid[inter_valid["user_id"].isin(set(elig_u.tolist()))]
    seed_indices = np.array(sorted(sub_inter[sub_inter["rating"] >= POSITIVE_THRESHOLD]["item_idx"].unique()), dtype=np.int32)
    sim_dict = build_seed_hybrid_dict(seed_indices, X_word, E_sem, cf_comp, top_k_sim=40)

    hot_order = np.argsort(-products["hot_score"].fillna(0.0).to_numpy(dtype=np.float64))
    cf_backed_mask = (cf_comp["item_deg"] >= 2) | cf_comp["has_cf_svd"]
    item_meta = build_item_meta(products)

    model_info = train_logistic_ranker(
        sub_inter, products, sim_dict, hot_order, cf_backed_mask, item_meta, seed=42, max_users=10000
    )

    payload = {
        "version": "2.0",
        "trained_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "features": FEATURE_NAMES,
        "scaler": model_info["scaler"],
        "weights": model_info["weights"],
        "intercept": model_info["intercept"],
        "feature_weights": model_info["feature_weights"],
        "hyperparams": {
            "w_tfidf": W_TFIDF,
            "w_sem": W_SEM,
            "w_iuf": W_IUF,
            "w_swing": W_SWING,
            "w_latent_cf": W_LATENT_CF,
            "w_cf_max": W_CF_MAX,
            "cf_conf_beta": CF_CONF_BETA,
            "shrink_lambda": SHRINK_LAMBDA,
            "min_co_users": MIN_CO_USERS,
            "mmr_lambda": MMR_LAMBDA,
            "exploration_rate": EXPLORATION_RATE,
            "time_decay": TIME_DECAY,
            "short_half_life_days": SHORT_HALF_LIFE_DAYS,
            "long_half_life_days": LONG_HALF_LIFE_DAYS,
            "short_term_weight": SHORT_TERM_WEIGHT,
            "long_term_weight": LONG_TERM_WEIGHT,
        },
        "training_stats": model_info["training_stats"],
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    log(f"精排权重已导出至 {out_path}，weights={payload['feature_weights']}")
    return payload


def main():
    t_start = time.time()
    conn = psycopg2.connect(**config.get_db_params())
    try:
        products = load_products(conn)
        inter = load_interactions(conn)

        compute_hot_score(conn, products)
        X_word, E_sem = build_content_features(products)

        item_to_idx = pd.Series(np.arange(len(products), dtype=np.int32), index=products["item_id"])
        pos = inter[(inter["rating"] >= POSITIVE_RATING) & inter["item_id"].isin(item_to_idx.index)]
        pos_item_idx = pos["item_id"].map(item_to_idx).to_numpy(dtype=np.int32)
        cf_comp = build_cf_components(len(products), pos_item_idx, pos["user_id"])

        export_ranker_weights(products, inter, X_word, E_sem, cf_comp, RANKER_JSON_PATH)
        del inter, pos

        compute_and_write_similarity(conn, products, X_word, E_sem, cf_comp)

        old = conn.autocommit
        conn.autocommit = True
        with conn.cursor() as cur:
            cur.execute("ANALYZE products; ANALYZE item_similarity;")
        conn.autocommit = old
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    log(f"阶段二离线计算与精排训练全部完成，总耗时 {time.time() - t_start:.1f}s")


if __name__ == "__main__":
    main()
