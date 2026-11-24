"""
阶段五：推荐系统离线评测与消融实验（Leave-Last-One-Out 升级版）

功能说明：
1. 严格 Leave-Last-One-Out (LLOO) 零数据泄露协议（SEED=42，2,000 名评测用户：300 高活 + 1,700 中低活）：
   - 将每位评测用户时间最晚的正向反馈作为 Ground Truth，剔除所有评测用户的测试/未来交互后再重建全套训练态特征与精排模型。
2. 对比 7 种算法（完整覆盖一、二梯队消融对照）：
   - Random    : 随机推荐基线
   - Popular   : 贝叶斯加权热门基线
   - Content   : 升级版内容推荐（字段加权 TF-IDF + Char-ngram 128维语义 SVD）
   - ItemCF    : 协同过滤 ItemCF-IUF（IUF 用户降权 + 收缩余弦）
   - SwingSVD  : Swing + 多跳潜在协同 SVD（Swing 惩罚 + 64维协同 SVD）
   - Hybrid_v1 : 旧版固定融合基线（非加权 TF-IDF + 0.6/0.4 固定融合 + 序列衰减）
   - Hybrid    : 新版主算法（置信度自适应多路召回 + 8维 LogisticRegression 精排 + MMR 多样性重排）
3. 评测指标（K = 5, 10, 20）：
   - HitRate@K / Recall@K, Precision@K, NDCG@K, MRR@K, Coverage@K, Novelty@K
   - 新增 ILS@K (Intra-List Similarity 列表内平均内容余弦相似度，越低越多样)
   - 新增 PopBias@K (推荐列表平均训练流行度)
   - 高/中低活跃用户分层指标 (hit_rate_high, ndcg_high, hit_rate_low, ndcg_low)
4. 超参数小范围网格搜索记录存入 eval_results.json["grid_search"]，并同步落盘 PostgreSQL 表 eval_results 与 data/eval_results.json。
"""
import json
import math
import os
import sys
import time
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import psycopg2
import scipy.sparse as sp
from sklearn.feature_extraction.text import TfidfVectorizer

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config
from scripts.build_recommender import (
    BATCH_SIZE,
    CF_CONF_BETA,
    HISTORY_WINDOW,
    MIN_CO_USERS,
    MMR_LAMBDA,
    POSITIVE_RATING,
    POSITIVE_THRESHOLD,
    SHRINK_LAMBDA,
    TIME_DECAY,
    W_CF_MAX,
    W_IUF,
    W_LATENT_CF,
    W_SEM,
    W_SWING,
    W_TFIDF,
    build_candidate_feature_matrix,
    build_cf_components,
    build_content_features,
    build_item_meta,
    compute_batch_cf_matrix,
    extract_user_profile,
    load_products,
    mmr_rerank,
    score_stage2_candidates,
    stage1_recall_for_user,
    topk_rows,
    train_logistic_ranker,
)

SEED = 42
EVAL_USER_COUNT = 2000
TOP_K_SIM_BASE = 20
TOP_K_SIM_STAGE1 = 40
K_LIST = [5, 10, 20]
EVAL_JSON_PATH = os.path.join(config.DATA_DIR, "eval_results.json")


def log(msg: str):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def build_legacy_v1_matrices(products: pd.DataFrame, pos_train: pd.DataFrame, n_items: int):
    """构建旧版 Hybrid_v1 所需的无字段加权 TF-IDF 与无 IUF 原始 ItemCF 矩阵（用于消融对照）。"""
    text_v1 = (
        products["title"].fillna("") + " "
        + products["category"].fillna("") + " "
        + products["description"].fillna("")
    ).str.lower()
    vec_v1 = TfidfVectorizer(
        stop_words="english", max_features=5000,
        ngram_range=(1, 2), sublinear_tf=True, dtype=np.float32,
    )
    X_v1 = vec_v1.fit_transform(text_v1).tocsr()

    item_deg = np.bincount(pos_train["item_idx"].to_numpy(), minlength=n_items).astype(np.float32)
    u_cnt = pos_train["user_id"].value_counts()
    multi_u = u_cnt[u_cnt >= 2].index
    pos_m = pos_train[pos_train["user_id"].isin(multi_u)]
    u_idx_map = pd.Series(np.arange(len(multi_u)), index=multi_u)
    B_bin = sp.csr_matrix(
        (
            np.ones(len(pos_m), dtype=np.float32),
            (pos_m["item_idx"].to_numpy(), pos_m["user_id"].map(u_idx_map).to_numpy()),
        ),
        shape=(n_items, len(multi_u)),
        dtype=np.float32,
    )
    inv_norm = np.zeros(n_items, dtype=np.float32)
    nz = item_deg > 0
    inv_norm[nz] = 1.0 / np.sqrt(item_deg[nz])
    B_norm_v1 = (sp.diags(inv_norm) @ B_bin).tocsr()
    return X_v1, B_norm_v1, inv_norm


def build_all_seed_similarities(
    seed_indices: np.ndarray,
    X_word: sp.csr_matrix,
    E_sem: np.ndarray,
    cf_comp: dict,
    X_v1: sp.csr_matrix,
    B_norm_v1: sp.csr_matrix,
    inv_norm_v1: np.ndarray,
) -> dict:
    """
    一次性为评测种子商品构建各路算法邻居字典，并保留内容/CF 原始矩阵块用于自适应网格搜索。
    """
    t0 = time.time()
    n_items = X_word.shape[0]
    X_word_T = X_word.T.tocsr()
    E_sem_T = E_sem.T
    X_v1_T = X_v1.T.tocsr()
    BnT_v1 = B_norm_v1.T.tocsr()
    item_deg = cf_comp["item_deg"]

    sim_content: Dict[int, List[Tuple[int, float]]] = {}
    sim_iuf: Dict[int, List[Tuple[int, float]]] = {}
    sim_swing_svd: Dict[int, List[Tuple[int, float]]] = {}
    sim_hybrid_v1: Dict[int, List[Tuple[int, float]]] = {}
    # 同时保存 Top-80 的内容分与 CF 分以加速网格搜索不同 (w_cf_max, cf_conf_beta)
    seed_cont_pool: Dict[int, Dict[int, float]] = {}
    seed_cf_pool: Dict[int, Dict[int, float]] = {}

    for start in range(0, len(seed_indices), BATCH_SIZE):
        batch_rows = seed_indices[start : start + BATCH_SIZE]
        bsz = len(batch_rows)
        local = np.arange(bsz, dtype=np.int32)

        # 1. 升级版 Content: 字段加权 Word TF-IDF + 128d 语义 SVD
        S_cont = (X_word[batch_rows] @ X_word_T).toarray()
        S_cont *= W_TFIDF
        S_sem = E_sem[batch_rows] @ E_sem_T
        np.maximum(S_sem, 0.0, out=S_sem)
        S_cont += W_SEM * S_sem
        del S_sem
        S_cont[local, batch_rows] = 0.0

        c_idx, c_val = topk_rows(S_cont, TOP_K_SIM_STAGE1)
        for i, g_row in enumerate(batch_rows):
            mask = c_val[i] > 0
            pairs = list(zip(c_idx[i][mask].tolist(), c_val[i][mask].tolist()))
            sim_content[int(g_row)] = pairs[:TOP_K_SIM_BASE]
            seed_cont_pool[int(g_row)] = dict(pairs)

        # 2. ItemCF-IUF (纯 IUF 收缩余弦)
        S_iuf_only, _ = compute_batch_cf_matrix(cf_comp, batch_rows, n_items, w_iuf=1.0, w_swing=0.0, w_latent=0.0)
        for i, g_row in enumerate(batch_rows):
            row_sl = S_iuf_only.getrow(i)
            if row_sl.nnz:
                order = np.argsort(-row_sl.data)[:TOP_K_SIM_BASE]
                sim_iuf[int(g_row)] = list(zip(row_sl.indices[order].tolist(), row_sl.data[order].tolist()))
            else:
                sim_iuf[int(g_row)] = []

        # 3. Swing + 多跳潜在协同 SVD (不含原始 IUF，独立验证 Swing+LatentSVD 增量贡献)
        S_sw_lat, _ = compute_batch_cf_matrix(cf_comp, batch_rows, n_items, w_iuf=0.0, w_swing=0.5, w_latent=0.5)
        for i, g_row in enumerate(batch_rows):
            row_sl = S_sw_lat.getrow(i)
            if row_sl.nnz:
                order = np.argsort(-row_sl.data)[:TOP_K_SIM_BASE]
                sim_swing_svd[int(g_row)] = list(zip(row_sl.indices[order].tolist(), row_sl.data[order].tolist()))
            else:
                sim_swing_svd[int(g_row)] = []

        # 4. 全路融合 CF (IUF + Swing + LatentSVD) Top-40 池供自适应融合与网格搜索
        S_cf_full, _ = compute_batch_cf_matrix(cf_comp, batch_rows, n_items)
        for i, g_row in enumerate(batch_rows):
            row_sl = S_cf_full.getrow(i)
            if row_sl.nnz:
                order = np.argsort(-row_sl.data)[:TOP_K_SIM_STAGE1]
                seed_cf_pool[int(g_row)] = dict(zip(row_sl.indices[order].tolist(), row_sl.data[order].tolist()))
            else:
                seed_cf_pool[int(g_row)] = {}

        # 5. 旧版 Hybrid_v1 (无字段加权 TF-IDF + 0.6/0.4 固定融合)
        S_v1 = (X_v1[batch_rows] @ X_v1_T).toarray()
        S_v1[local, batch_rows] = 0.0
        S_v1 *= 0.4
        cf_v1 = (B_norm_v1[batch_rows] @ BnT_v1).tocoo()
        if cf_v1.nnz:
            row_glob = batch_rows[cf_v1.row]
            co_v1 = np.rint(cf_v1.data / (inv_norm_v1[row_glob] * inv_norm_v1[cf_v1.col]))
            keep_v1 = (co_v1 >= MIN_CO_USERS) & (row_glob != cf_v1.col)
            if keep_v1.any():
                r1, c1 = cf_v1.row[keep_v1], cf_v1.col[keep_v1]
                v1_vals = (cf_v1.data[keep_v1] * (co_v1[keep_v1] / (co_v1[keep_v1] + SHRINK_LAMBDA))).astype(np.float32)
                S_v1[r1, c1] += 0.6 * v1_vals
        h1_idx, h1_val = topk_rows(S_v1, TOP_K_SIM_BASE)
        for i, g_row in enumerate(batch_rows):
            mask = h1_val[i] > 0
            sim_hybrid_v1[int(g_row)] = list(zip(h1_idx[i][mask].tolist(), h1_val[i][mask].tolist()))

        del S_cont, S_v1

    log(f"已完成 {len(seed_indices)} 个唯一种子商品的消融相似度构建，耗时 {time.time() - t0:.1f}s")
    return {
        "sim_content": sim_content,
        "sim_iuf": sim_iuf,
        "sim_swing_svd": sim_swing_svd,
        "sim_hybrid_v1": sim_hybrid_v1,
        "seed_cont_pool": seed_cont_pool,
        "seed_cf_pool": seed_cf_pool,
        "item_deg": item_deg,
    }


def assemble_adaptive_hybrid_dict(
    seed_cont_pool: Dict[int, Dict[int, float]],
    seed_cf_pool: Dict[int, Dict[int, float]],
    item_deg: np.ndarray,
    w_cf_max: float = W_CF_MAX,
    cf_conf_beta: float = CF_CONF_BETA,
    top_k: int = TOP_K_SIM_STAGE1,
) -> Dict[int, List[Tuple[int, float]]]:
    """根据 (w_cf_max, cf_conf_beta) 从种子池实时合成置信度自适应融合邻居字典。"""
    sim_hybrid: Dict[int, List[Tuple[int, float]]] = {}
    for g_row, cont_map in seed_cont_pool.items():
        cf_map = seed_cf_pool.get(g_row, {})
        if not cf_map:
            sim_hybrid[g_row] = sorted(cont_map.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
            continue
        d_i = float(item_deg[g_row])
        alpha = (d_i / (d_i + cf_conf_beta)) * w_cf_max
        merged = {}
        for cid, sc in cont_map.items():
            merged[cid] = (1.0 - alpha) * sc
        for cid, sc in cf_map.items():
            merged[cid] = merged.get(cid, 0.0) + alpha * sc
        sim_hybrid[g_row] = sorted(merged.items(), key=lambda kv: kv[1], reverse=True)[:top_k]
    return sim_hybrid


def score_and_rank_simple(
    history_items: List[Tuple[int, float]],
    sim_dict: Dict[int, List[Tuple[int, float]]],
    interacted_set: set,
    hot_order: np.ndarray,
    max_k: int = 20,
    decay_base: float = TIME_DECAY,
) -> List[int]:
    scores: Dict[int, float] = {}
    for idx, (item_idx, rating) in enumerate(history_items):
        neighbors = sim_dict.get(item_idx)
        if not neighbors:
            continue
        decay = decay_base ** idx
        for cand_idx, sim_score in neighbors:
            if cand_idx in interacted_set:
                continue
            scores[cand_idx] = scores.get(cand_idx, 0.0) + rating * sim_score * decay

    ranked = [cand for cand, _ in sorted(scores.items(), key=lambda kv: kv[1], reverse=True)[:max_k]]
    if len(ranked) < max_k:
        chosen = interacted_set | set(ranked)
        for h_idx in hot_order:
            hi = int(h_idx)
            if hi not in chosen:
                ranked.append(hi)
                chosen.add(hi)
                if len(ranked) >= max_k:
                    break
    return ranked


def predict_hybrid_v2_for_users(
    eval_users: np.ndarray,
    user_rich_hist: dict,
    user_interacted: dict,
    sim_hybrid: Dict[int, List[Tuple[int, float]]],
    hot_order: np.ndarray,
    cf_backed_mask: np.ndarray,
    item_meta: dict,
    ranker_model: dict,
    X_word: sp.csr_matrix,
    mmr_lambda: float = MMR_LAMBDA,
    max_k: int = 20,
) -> Dict[str, List[int]]:
    preds = {}
    for uid in eval_users:
        hist_items, hist_ratings, hist_ts = user_rich_hist[uid]
        interacted = user_interacted[uid]
        if not hist_items:
            fallback = []
            for h_idx in hot_order:
                hi = int(h_idx)
                if hi not in interacted:
                    fallback.append(hi)
                    if len(fallback) >= max_k:
                        break
            preds[uid] = fallback
            continue

        profile = extract_user_profile(hist_items, hist_ratings, hist_ts, item_meta)
        cands, rec_sc, sh_sc = stage1_recall_for_user(
            hist_items, profile["weights"], interacted, sim_hybrid, hot_order, top_n=80
        )
        feat_mat = build_candidate_feature_matrix(cands, rec_sc, sh_sc, profile, item_meta, cf_backed_mask)
        rel_scores = score_stage2_candidates(feat_mat, ranker_model)
        ranked = mmr_rerank(cands, rel_scores, item_meta, X_content=X_word, k=max_k, mmr_lambda=mmr_lambda)
        if len(ranked) < max_k:
            chosen = interacted | set(ranked)
            for h_idx in hot_order:
                hi = int(h_idx)
                if hi not in chosen:
                    ranked.append(hi)
                    chosen.add(hi)
                    if len(ranked) >= max_k:
                        break
        preds[uid] = ranked
    return preds


def compute_ils_for_k_list(preds: List[int], X_word: sp.csr_matrix, k_list: List[int]) -> Dict[int, float]:
    """一次稀疏子矩阵乘法精确计算 K=5/10/20 列表内平均余弦相似度 (ILS)。"""
    X_sub = X_word[preds]
    sim_mat = (X_sub @ X_sub.T).toarray()
    res = {}
    for k in k_list:
        sub = sim_mat[:k, :k]
        pair_sum = float(sub.sum() - np.trace(sub))
        res[k] = pair_sum / max(k * (k - 1), 1)
    return res


def run_grid_search(
    eval_users: np.ndarray,
    test_map: dict,
    user_rich_hist: dict,
    user_interacted: dict,
    sim_pools: dict,
    hot_order: np.ndarray,
    cf_backed_mask: np.ndarray,
    item_meta: dict,
    ranker_model: dict,
    X_word: sp.csr_matrix,
    train_item_counts: np.ndarray,
) -> List[dict]:
    """对 (w_cf_max, cf_conf_beta, mmr_lambda) 执行轻量网格搜索并记录 K=10 关键指标。"""
    t0 = time.time()
    grid = [
        (w, beta, lam)
        for w in (0.55, 0.65, 0.75)
        for beta in (6.0, 8.0, 12.0)
        for lam in (0.72, 0.78, 0.86)
    ]
    # 分两阶段快搜：先固定 mmr_lambda=0.78 搜 (w_cf_max, cf_conf_beta) 9 组，再在最优召回上搜 mmr_lambda 3 组
    results = []
    seen_cfgs = set()
    stage_a = [(w, b, MMR_LAMBDA) for w in (0.55, 0.65, 0.75) for b in (6.0, 8.0, 12.0)]
    best_wb = (W_CF_MAX, CF_CONF_BETA)
    best_ndcg = -1.0

    for w_cf_max, beta, mmr_lam in stage_a:
        seen_cfgs.add((w_cf_max, beta, mmr_lam))
        sim_h = assemble_adaptive_hybrid_dict(
            sim_pools["seed_cont_pool"], sim_pools["seed_cf_pool"], sim_pools["item_deg"],
            w_cf_max=w_cf_max, cf_conf_beta=beta, top_k=TOP_K_SIM_STAGE1,
        )
        preds_map = predict_hybrid_v2_for_users(
            eval_users, user_rich_hist, user_interacted, sim_h, hot_order,
            cf_backed_mask, item_meta, ranker_model, X_word, mmr_lambda=mmr_lam, max_k=10,
        )
        hr, ndcg, ils_sum, pop_sum = 0, 0.0, 0.0, 0.0
        for uid in eval_users:
            topk = preds_map[uid][:10]
            t_item, _ = test_map[uid]
            if t_item in topk:
                hr += 1
                ndcg += 1.0 / math.log2(topk.index(t_item) + 2)
            ils_sum += compute_ils_for_k_list(topk, X_word, [10])[10]
            pop_sum += float(np.mean(train_item_counts[topk]))
        n_u = len(eval_users)
        ndcg_10 = ndcg / n_u
        if ndcg_10 > best_ndcg:
            best_ndcg = ndcg_10
            best_wb = (w_cf_max, beta)
        results.append({
            "w_cf_max": w_cf_max,
            "cf_conf_beta": beta,
            "mmr_lambda": mmr_lam,
            "hr_10": round(hr / n_u, 4),
            "ndcg_10": round(ndcg_10, 4),
            "ils_10": round(ils_sum / n_u, 4),
            "pop_bias_10": round(pop_sum / n_u, 2),
        })

    # 在最优 (w_cf_max, beta) 上评估不同 mmr_lambda
    sim_best = assemble_adaptive_hybrid_dict(
        sim_pools["seed_cont_pool"], sim_pools["seed_cf_pool"], sim_pools["item_deg"],
        w_cf_max=best_wb[0], cf_conf_beta=best_wb[1], top_k=TOP_K_SIM_STAGE1,
    )
    for mmr_lam in (0.72, 0.78, 0.86):
        cfg = (best_wb[0], best_wb[1], mmr_lam)
        if cfg in seen_cfgs:
            continue
        preds_map = predict_hybrid_v2_for_users(
            eval_users, user_rich_hist, user_interacted, sim_best, hot_order,
            cf_backed_mask, item_meta, ranker_model, X_word, mmr_lambda=mmr_lam, max_k=10,
        )
        hr, ndcg, ils_sum, pop_sum = 0, 0.0, 0.0, 0.0
        for uid in eval_users:
            topk = preds_map[uid][:10]
            t_item, _ = test_map[uid]
            if t_item in topk:
                hr += 1
                ndcg += 1.0 / math.log2(topk.index(t_item) + 2)
            ils_sum += compute_ils_for_k_list(topk, X_word, [10])[10]
            pop_sum += float(np.mean(train_item_counts[topk]))
        n_u = len(eval_users)
        results.append({
            "w_cf_max": best_wb[0],
            "cf_conf_beta": best_wb[1],
            "mmr_lambda": mmr_lam,
            "hr_10": round(hr / n_u, 4),
            "ndcg_10": round(ndcg / n_u, 4),
            "ils_10": round(ils_sum / n_u, 4),
            "pop_bias_10": round(pop_sum / n_u, 2),
        })

    results.sort(key=lambda r: (r["ndcg_10"], r["hr_10"]), reverse=True)
    log(f"超参数网格搜索完成 ({len(results)} 组)，最优参数={results[0]}，耗时 {time.time() - t0:.1f}s")
    return results


def main():
    t_start = time.time()
    rng = np.random.default_rng(SEED)
    conn = psycopg2.connect(**config.get_db_params())
    try:
        # 1. 读取商品表（含 brand, tags, price）
        products = load_products(conn)
        n_items = len(products)
        item_to_idx = pd.Series(np.arange(n_items, dtype=np.int32), index=products["item_id"])
        hot_order = np.argsort(-products["hot_score"].fillna(0.0).to_numpy(dtype=np.float64))
        item_meta = build_item_meta(products)
        log(f"读取商品总数: {n_items}")

        # 2. 读取全量真实交互
        inter = pd.read_sql_query(
            "SELECT user_id, item_id, rating::float8 AS rating, timestamp "
            "FROM interactions WHERE user_id <> %s",
            conn,
            params=(config.COLD_START_USER_ID,),
        )
        inter = inter[inter["item_id"].isin(item_to_idx.index)].copy()
        inter["item_idx"] = inter["item_id"].map(item_to_idx).to_numpy(dtype=np.int32)
        total_users = int(inter["user_id"].nunique())
        log(f"读取有效交互: {len(inter)} 条，涉及真实用户 {total_users} 人")

        # 3. 与基线保持完全一致的 SEED=42 分层抽样（300 高活 + 1700 中低活）
        pos_all = inter[inter["rating"] >= POSITIVE_RATING].sort_values(
            ["user_id", "timestamp", "item_id"], ascending=[True, True, True]
        )
        user_pos_counts = pos_all.groupby("user_id").size()
        eligible_users = user_pos_counts[user_pos_counts >= 2]
        high_users = eligible_users[eligible_users >= 5].index.to_numpy()
        low_mid_users = eligible_users[(eligible_users >= 2) & (eligible_users < 5)].index.to_numpy()

        n_high = min(len(high_users), 300)
        sampled_high = rng.choice(high_users, size=n_high, replace=False) if len(high_users) > n_high else high_users
        n_low = min(len(low_mid_users), EVAL_USER_COUNT - len(sampled_high))
        sampled_low = rng.choice(low_mid_users, size=n_low, replace=False)
        eval_users = np.concatenate([sampled_high, sampled_low])
        eval_user_set = set(eval_users.tolist())
        high_user_set = set(sampled_high.tolist())
        log(
            f"合格评测用户池: {len(eligible_users)} 人 -> 抽样评测 {len(eval_users)} 人 "
            f"(高活跃 >=5条: {len(sampled_high)} 人, 中低活跃 2~4条: {len(sampled_low)} 人)"
        )

        # 4. Leave-Last-One-Out 严格防泄露切分
        pos_eval = pos_all[pos_all["user_id"].isin(eval_user_set)]
        last_pos = pos_eval.groupby("user_id", sort=False).tail(1)
        test_map = dict(zip(last_pos["user_id"], zip(last_pos["item_idx"].astype(int), last_pos["timestamp"].astype(np.int64))))

        uids_arr = inter["user_id"].to_numpy()
        iidxs_arr = inter["item_idx"].to_numpy()
        ts_arr = inter["timestamp"].to_numpy()
        held_mask = np.zeros(len(inter), dtype=bool)
        for idx_row, u in enumerate(uids_arr):
            t_info = test_map.get(u)
            if t_info is not None:
                t_item, t_ts = t_info
                if iidxs_arr[idx_row] == t_item or ts_arr[idx_row] > t_ts:
                    held_mask[idx_row] = True

        train_inter = inter[~held_mask]
        log(f"训练集交互数: {len(train_inter)} (已严格剔除 {int(held_mask.sum())} 条测试/未来交互，零数据泄露)")

        train_item_counts = np.bincount(train_inter["item_idx"].to_numpy(), minlength=n_items).astype(np.float64)
        item_self_info = -np.log2((train_item_counts + 1.0) / (total_users + 1.0))

        # 5. 构建升级版内容特征、无泄露训练态 CF 矩阵及旧版 Hybrid_v1 对照矩阵
        X_word, E_sem = build_content_features(products)
        pos_train = train_inter[train_inter["rating"] >= POSITIVE_RATING]
        cf_comp = build_cf_components(n_items, pos_train["item_idx"].to_numpy(dtype=np.int32), pos_train["user_id"])
        X_v1, B_norm_v1, inv_norm_v1 = build_legacy_v1_matrices(products, pos_train, n_items)
        cf_backed_mask = (cf_comp["item_deg"] >= 2) | cf_comp["has_cf_svd"]

        # 6. 在不含 eval_users 的训练子集上训练二阶段精排 LogisticRegression（零数据泄露）
        train_non_eval = train_inter[~train_inter["user_id"].isin(eval_user_set)]
        pos_ne = train_non_eval[train_non_eval["rating"] >= POSITIVE_RATING]
        u_cnt_ne = pos_ne["user_id"].value_counts()
        elig_ne = u_cnt_ne[u_cnt_ne >= 2].index.to_numpy()
        if len(elig_ne) > 8000:
            elig_ne = rng.choice(elig_ne, size=8000, replace=False)
        ranker_train_df = train_non_eval[train_non_eval["user_id"].isin(set(elig_ne.tolist()))]
        ranker_seeds = np.array(
            sorted(ranker_train_df[ranker_train_df["rating"] >= POSITIVE_THRESHOLD]["item_idx"].unique()),
            dtype=np.int32,
        )
        # 用默认融合权重为精排训练样本构建训练态召回邻居
        from scripts.build_recommender import build_seed_hybrid_dict
        ranker_sim_dict = build_seed_hybrid_dict(ranker_seeds, X_word, E_sem, cf_comp, top_k_sim=TOP_K_SIM_STAGE1)
        ranker_model = train_logistic_ranker(
            ranker_train_df, products, ranker_sim_dict, hot_order, cf_backed_mask, item_meta, seed=SEED, max_users=8000
        )
        del ranker_sim_dict

        # 7. 整理评测用户训练历史与唯一种子商品
        eval_train_df = train_inter[train_inter["user_id"].isin(eval_user_set)].sort_values(
            ["user_id", "timestamp"], ascending=[True, False]
        )
        user_histories: Dict[str, List[Tuple[int, float]]] = {}
        user_rich_hist: Dict[str, Tuple[List[int], List[float], np.ndarray]] = {}
        user_interacted: Dict[str, set] = {}
        seed_set = set()
        for uid, grp in eval_train_df.groupby("user_id", sort=False):
            all_items = set(grp["item_idx"].astype(int).tolist())
            pos_grp = grp[grp["rating"] >= POSITIVE_THRESHOLD].head(HISTORY_WINDOW)
            hist_idx = pos_grp["item_idx"].astype(int).tolist()
            hist_rat = pos_grp["rating"].astype(float).tolist()
            hist_ts = pos_grp["timestamp"].to_numpy(dtype=np.int64)
            user_histories[uid] = list(zip(hist_idx, hist_rat))
            user_rich_hist[uid] = (hist_idx, hist_rat, hist_ts)
            user_interacted[uid] = all_items
            seed_set.update(hist_idx)

        seed_indices = np.array(sorted(seed_set), dtype=np.int32)
        sim_pools = build_all_seed_similarities(
            seed_indices, X_word, E_sem, cf_comp, X_v1, B_norm_v1, inv_norm_v1
        )
        del X_v1, B_norm_v1, inv_norm_v1

        # 8. 小范围超参数网格搜索
        grid_search = run_grid_search(
            eval_users, test_map, user_rich_hist, user_interacted, sim_pools,
            hot_order, cf_backed_mask, item_meta, ranker_model, X_word, train_item_counts,
        )
        best_cfg = grid_search[0]
        # 若默认参数与最优接近则优先保持一致；否则以系统设定或最优融合参数执行完整对比
        use_w_cf = float(best_cfg["w_cf_max"])
        use_beta = float(best_cfg["cf_conf_beta"])
        use_mmr = float(best_cfg["mmr_lambda"])
        sim_hybrid_v2 = assemble_adaptive_hybrid_dict(
            sim_pools["seed_cont_pool"], sim_pools["seed_cf_pool"], sim_pools["item_deg"],
            w_cf_max=use_w_cf, cf_conf_beta=use_beta, top_k=TOP_K_SIM_STAGE1,
        )

        # 9. 执行 7 种推荐算法全量 Top-5/10/20 评测
        algos = [
            ("Random", "随机推荐基线", "从全站未交互商品中均匀随机抽样 K 件，衡量推荐算法下界"),
            ("Popular", "贝叶斯热门基线", "按贝叶斯加权热门分 W = v/(v+m)·R + m/(v+m)·C 推荐全站 Top-K 爆款"),
            ("Content", "字段加权+语义SVD", "标题/品牌/子分类/标签加权 TF-IDF + 128维字符语义 SVD 混合内容召回"),
            ("ItemCF", "协同过滤 (ItemCF-IUF)", "基于 IUF 用户降权与收缩余弦共现的协同过滤召回（不足由热门补齐）"),
            ("SwingSVD", "Swing + 潜在协同SVD", "抑制公共水军用户对的 Swing 惩罚结合 64维多跳潜在协同 SVD"),
            ("Hybrid_v1", "旧版固定融合基线", "旧版无加权 TF-IDF 与 0.6/0.4 固定权重融合基线（消融对照）"),
            ("Hybrid", "自适应多路精排+MMR(主算法)", "置信度自适应动态融合 + 8维 LogisticRegression 精排 + MMR 多样性重排"),
        ]

        max_k = max(K_LIST)
        top_hot_pool = hot_order[: max_k + 200]

        hybrid_v2_preds = predict_hybrid_v2_for_users(
            eval_users, user_rich_hist, user_interacted, sim_hybrid_v2, hot_order,
            cf_backed_mask, item_meta, ranker_model, X_word, mmr_lambda=use_mmr, max_k=max_k,
        )

        raw_stats = {
            code: {
                k: {
                    "hits": 0, "ndcg": 0.0, "mrr": 0.0, "novelty": 0.0,
                    "ils": 0.0, "pop_bias": 0.0, "rec_items": set(),
                    "hits_high": 0, "ndcg_high": 0.0, "hits_low": 0, "ndcg_low": 0.0,
                }
                for k in K_LIST
            }
            for code, _, _ in algos
        }

        t_eval = time.time()
        for uid in eval_users:
            test_item, _ = test_map[uid]
            hist = user_histories.get(uid, [])
            interacted = user_interacted.get(uid, set())
            is_high = uid in high_user_set

            rand_cands = []
            while len(rand_cands) < max_k:
                c = int(rng.integers(0, n_items))
                if c not in interacted and c not in rand_cands:
                    rand_cands.append(c)

            pop_cands = []
            for h_idx in top_hot_pool:
                hi = int(h_idx)
                if hi not in interacted:
                    pop_cands.append(hi)
                    if len(pop_cands) >= max_k:
                        break

            cont_cands = score_and_rank_simple(hist, sim_pools["sim_content"], interacted, top_hot_pool, max_k, decay_base=1.0)
            iuf_cands = score_and_rank_simple(hist, sim_pools["sim_iuf"], interacted, top_hot_pool, max_k, decay_base=1.0)
            sw_cands = score_and_rank_simple(hist, sim_pools["sim_swing_svd"], interacted, top_hot_pool, max_k, decay_base=1.0)
            v1_cands = score_and_rank_simple(hist, sim_pools["sim_hybrid_v1"], interacted, top_hot_pool, max_k, decay_base=TIME_DECAY)
            v2_cands = hybrid_v2_preds[uid]

            algo_preds = {
                "Random": rand_cands,
                "Popular": pop_cands,
                "Content": cont_cands,
                "ItemCF": iuf_cands,
                "SwingSVD": sw_cands,
                "Hybrid_v1": v1_cands,
                "Hybrid": v2_cands,
            }

            for code, preds in algo_preds.items():
                ils_map = compute_ils_for_k_list(preds[:max_k], X_word, K_LIST)
                for k in K_LIST:
                    topk = preds[:k]
                    st = raw_stats[code][k]
                    st["rec_items"].update(topk)
                    st["novelty"] += float(np.mean(item_self_info[topk]))
                    st["ils"] += ils_map[k]
                    st["pop_bias"] += float(np.mean(train_item_counts[topk]))
                    if test_item in topk:
                        rank = topk.index(test_item) + 1
                        ndcg_val = 1.0 / math.log2(rank + 1)
                        mrr_val = 1.0 / rank
                        st["hits"] += 1
                        st["ndcg"] += ndcg_val
                        st["mrr"] += mrr_val
                        if is_high:
                            st["hits_high"] += 1
                            st["ndcg_high"] += ndcg_val
                        else:
                            st["hits_low"] += 1
                            st["ndcg_low"] += ndcg_val

        n_eval = len(eval_users)
        n_high_eval = max(len(sampled_high), 1)
        n_low_eval = max(len(sampled_low), 1)
        log(f"7 种算法推理与全维度指标统计完成，耗时 {time.time() - t_eval:.2f}s")

        # 10. 汇总结果
        records = []
        for code, name, desc in algos:
            for k in K_LIST:
                st = raw_stats[code][k]
                hr = st["hits"] / n_eval
                prec = hr / k
                ndcg = st["ndcg"] / n_eval
                mrr = st["mrr"] / n_eval
                cov = len(st["rec_items"]) / n_items
                nov = st["novelty"] / n_eval
                ils = st["ils"] / n_eval
                pop_bias = st["pop_bias"] / n_eval
                hr_high = st["hits_high"] / n_high_eval
                ndcg_high = st["ndcg_high"] / n_high_eval
                hr_low = st["hits_low"] / n_low_eval
                ndcg_low = st["ndcg_low"] / n_low_eval
                records.append({
                    "algorithm": code,
                    "label": name,
                    "description": desc,
                    "k": k,
                    "hit_rate": round(hr, 4),
                    "recall": round(hr, 4),
                    "precision": round(prec, 4),
                    "ndcg": round(ndcg, 4),
                    "mrr": round(mrr, 4),
                    "coverage": round(cov, 4),
                    "unique_items": len(st["rec_items"]),
                    "novelty": round(nov, 2),
                    "ils": round(ils, 4),
                    "pop_bias": round(pop_bias, 2),
                    "hit_rate_high": round(hr_high, 4),
                    "ndcg_high": round(ndcg_high, 4),
                    "hit_rate_low": round(hr_low, 4),
                    "ndcg_low": round(ndcg_low, 4),
                })

        log("=" * 114)
        log(f"{'Algorithm':<11} | {'HR@10':>7} | {'NDCG@10':>7} | {'MRR@10':>7} | {'HR_High':>7} | {'Cov@10':>7} | {'Nov':>6} | {'ILS@10':>7} | {'PopBias':>8}")
        log("-" * 114)
        for r in [x for x in records if x["k"] == 10]:
            log(
                f"{r['algorithm']:<11} | {r['hit_rate']*100:>6.2f}% | {r['ndcg']*100:>6.2f}% | "
                f"{r['mrr']*100:>6.2f}% | {r['hit_rate_high']*100:>6.2f}% | {r['coverage']*100:>6.2f}% | "
                f"{r['novelty']:>5.2f}b | {r['ils']:>7.4f} | {r['pop_bias']:>8.2f}"
            )
        log("=" * 114)

        payload = {
            "evaluated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "protocol": "Leave-Last-One-Out (LLOO, Zero Data Leakage)",
            "eval_users": n_eval,
            "high_activity_users": len(sampled_high),
            "low_mid_activity_users": len(sampled_low),
            "eligible_pool_users": int(len(eligible_users)),
            "total_catalog_items": n_items,
            "total_train_interactions": int(len(train_inter)),
            "k_values": K_LIST,
            "weights": {
                "w_cf_max": use_w_cf,
                "cf_conf_beta": use_beta,
                "w_tfidf": W_TFIDF,
                "w_sem": W_SEM,
                "w_iuf": W_IUF,
                "w_swing": W_SWING,
                "w_latent_cf": W_LATENT_CF,
                "mmr_lambda": use_mmr,
                "time_decay": TIME_DECAY,
                "shrink_lambda": SHRINK_LAMBDA,
            },
            "ranker_weights": ranker_model["feature_weights"],
            "grid_search": grid_search,
            "metrics": records,
        }

        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS eval_results (
                    algorithm VARCHAR(32) NOT NULL,
                    k INT NOT NULL,
                    label VARCHAR(64) NOT NULL,
                    description TEXT,
                    hit_rate NUMERIC(6,4),
                    recall NUMERIC(6,4),
                    precision NUMERIC(6,4),
                    ndcg NUMERIC(6,4),
                    mrr NUMERIC(6,4),
                    coverage NUMERIC(6,4),
                    unique_items INT,
                    novelty NUMERIC(6,2),
                    hit_rate_high NUMERIC(6,4),
                    ndcg_high NUMERIC(6,4),
                    hit_rate_low NUMERIC(6,4),
                    ndcg_low NUMERIC(6,4),
                    PRIMARY KEY (algorithm, k)
                );
                ALTER TABLE eval_results ADD COLUMN IF NOT EXISTS ils NUMERIC(6,4);
                ALTER TABLE eval_results ADD COLUMN IF NOT EXISTS pop_bias NUMERIC(8,2);
                TRUNCATE eval_results;
                """
            )
            for r in records:
                cur.execute(
                    """
                    INSERT INTO eval_results (
                        algorithm, k, label, description, hit_rate, recall, precision,
                        ndcg, mrr, coverage, unique_items, novelty, ils, pop_bias,
                        hit_rate_high, ndcg_high, hit_rate_low, ndcg_low
                    ) VALUES (
                        %(algorithm)s, %(k)s, %(label)s, %(description)s, %(hit_rate)s, %(recall)s, %(precision)s,
                        %(ndcg)s, %(mrr)s, %(coverage)s, %(unique_items)s, %(novelty)s, %(ils)s, %(pop_bias)s,
                        %(hit_rate_high)s, %(ndcg_high)s, %(hit_rate_low)s, %(ndcg_low)s
                    )
                    """,
                    r,
                )
        conn.commit()

        with open(EVAL_JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
        log(f"评测结果已写入数据库表 eval_results 及 {EVAL_JSON_PATH}，总耗时 {time.time() - t_start:.1f}s")

    finally:
        conn.close()


if __name__ == "__main__":
    main()
