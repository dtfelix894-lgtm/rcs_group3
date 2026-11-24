"""
在线推荐精排引擎（第一、二梯队核心，仅依赖 Python 标准库，无重型 ML 依赖）。

在线链路：
  1. 负反馈抑制：识别历史 rating <= 2.5 的商品，剔除自身并对相似邻居及同品牌/子分类降权；
  2. 真实时间差指数衰减 + 长短期兴趣融合：兼容 ms/s 时间戳，短期(14天, 0.65) + 长期(180天, 0.35)，
     时间戳几乎相同时平滑退化为序列衰减；
  3. 价格带偏好建模：基于正向交互价格中位数与离散度计算候选价格契合度；
  4. Stage-1 多路召回（Top-80）：相似协同召回 + 品牌/子分类偏好召回 + 热门补位；
  5. Stage-2 精排：加载 data/ranker_weights.json（缺失时安全回退默认权重），8 维特征标准化 + Logistic 打分；
  6. MMR 多样性重排 + 品牌/子分类/同款规格变体打散；
  7. Thompson Sampling 探索：对冷启动与稀疏用户按 Beta 后验采样混入约 15% 高潜力好物，
     为每条推荐附带 reason_tags 与 rank_stage，并返回 pipeline_info。
"""
import json
import math
import os
import random
import re
import threading
import time
from typing import Any, Optional

import config

LIST_COLUMNS = """
    p.item_id, p.title, COALESCE(p.title_zh, p.title) AS title_zh,
    p.price::float8 AS price, p.avg_rating::float8 AS avg_rating,
    p.rating_num, p.category, p.sub_category, p.image_url, p.hot_score::float8 AS hot_score,
    COALESCE(p.brand, '') AS brand, COALESCE(p.tags, '{}') AS tags,
    COALESCE(p.image_ok, TRUE) AS image_ok
"""

POSITIVE_THRESHOLD = 3.5
NEGATIVE_THRESHOLD = 2.5
HISTORY_WINDOW = 20
STAGE1_LIMIT = 80

REASON_COLD_START = "🔥 全站高分热销精选（冷启动推荐）"
REASON_FILL = "🔥 全站高分热销精选（为您补充）"
REASON_PREF = "🎯 根据您关注的「{cat}」为您精选"
REASON_PREF_FILL = "🎯 根据您关注的「{cat}」为您补充"
REASON_EXPLORE = "✨ 高潜力口碑好物探索（多样化发现）"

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

DEFAULT_RANKER_WEIGHTS = {
    "features": FEATURE_NAMES,
    "weights": [1.85, 0.55, 0.45, 0.50, 0.65, 0.40, 0.55, 0.70],
    "intercept": -1.20,
    "scaler_mean": [0.35, 0.65, 0.60, 0.55, 0.30, 0.10, 0.30, 0.50],
    "scaler_scale": [0.30, 0.20, 0.25, 0.25, 0.35, 0.25, 0.35, 0.50],
    "mmr_lambda": 0.78,
    "exploration_rate": 0.15,
    "short_half_life_days": 14.0,
    "long_half_life_days": 180.0,
    "short_weight": 0.65,
    "long_weight": 0.35,
}

WEIGHTS_PATH = os.path.join(config.DATA_DIR, "ranker_weights.json")
_weights_lock = threading.Lock()
_weights_cache: dict[str, Any] = {"mtime": None, "data": None}

_VARIANT_PAREN_RE = re.compile(
    r"\(([^)]*\b(?:oz|fl\.?\s*oz|ml|l|g|kg|mg|lb|count|ct|pack|pk|pcs|pieces?|set|pair|inch|in|cm|mm)\b[^)]*)\)",
    re.IGNORECASE,
)
_VARIANT_UNIT_RE = re.compile(
    r"\b(?:pack\s+of\s+\d+|\d+(?:\.\d+)?\s*(?:fl\.?\s*oz|oz|ml|g|kg|mg|lb|count|ct|pack|pk|pcs|pieces?))\b",
    re.IGNORECASE,
)
_NON_ALNUM_RE = re.compile(r"[^a-z0-9\s]+")


def _short_title(title: str, n: int = 22) -> str:
    return title if len(title) <= n else title[:n] + "..."


def canonical_title(title: str) -> str:
    """剥离容量/件数/括号规格，用于同款多规格变体去重。"""
    s = (title or "").lower()
    s = _VARIANT_PAREN_RE.sub(" ", s)
    s = _VARIANT_UNIT_RE.sub(" ", s)
    s = _NON_ALNUM_RE.sub(" ", s)
    tokens = [t for t in s.split() if not t.isdigit()]
    return " ".join(tokens[:10])


def _title_tokens(title: str) -> set[str]:
    canon = canonical_title(title)
    return {t for t in canon.split() if len(t) >= 3}


def _coerce_float_list(raw: Any, default: list[float], length: int) -> list[float]:
    if isinstance(raw, dict):
        return [float(raw.get(k, default[i])) for i, k in enumerate(FEATURE_NAMES)]
    if isinstance(raw, list):
        if raw and isinstance(raw[0], list):
            raw = raw[0]
        if len(raw) == length:
            return [float(x) for x in raw]
    return list(default)


def load_ranker_weights() -> tuple[dict[str, Any], str]:
    """按文件修改时间热加载 data/ranker_weights.json，缺失或格式异常时安全回退默认权重。"""
    with _weights_lock:
        if not os.path.isfile(WEIGHTS_PATH):
            return dict(DEFAULT_RANKER_WEIGHTS), "default_fallback"
        try:
            mtime = os.path.getmtime(WEIGHTS_PATH)
            if _weights_cache["data"] is not None and _weights_cache["mtime"] == mtime:
                return _weights_cache["data"], "ranker_weights.json"
            with open(WEIGHTS_PATH, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except Exception:
            return dict(DEFAULT_RANKER_WEIGHTS), "default_fallback"

        n_feat = len(FEATURE_NAMES)
        scaler = raw.get("scaler") if isinstance(raw.get("scaler"), dict) else {}
        hp = raw.get("hyperparams") if isinstance(raw.get("hyperparams"), dict) else {}
        td = raw.get("time_decay") if isinstance(raw.get("time_decay"), dict) else {}

        weights = _coerce_float_list(
            raw.get("weights") or raw.get("coef") or raw.get("feature_weights"),
            DEFAULT_RANKER_WEIGHTS["weights"],
            n_feat,
        )
        mean = _coerce_float_list(
            scaler.get("mean") or raw.get("scaler_mean") or raw.get("mean") or raw.get("feature_mean"),
            DEFAULT_RANKER_WEIGHTS["scaler_mean"],
            n_feat,
        )
        scale_raw = _coerce_float_list(
            scaler.get("scale") or scaler.get("std") or raw.get("scaler_scale") or raw.get("scale") or raw.get("std") or raw.get("feature_std"),
            DEFAULT_RANKER_WEIGHTS["scaler_scale"],
            n_feat,
        )
        scale = [s if abs(s) > 1e-6 else 1.0 for s in scale_raw]

        intercept_val = raw.get("intercept")
        if intercept_val is None:
            intercept_val = raw.get("bias", DEFAULT_RANKER_WEIGHTS["intercept"])
        if isinstance(intercept_val, list):
            intercept_val = intercept_val[0] if intercept_val else DEFAULT_RANKER_WEIGHTS["intercept"]

        parsed = {
            "features": list(raw.get("features") or raw.get("feature_names") or FEATURE_NAMES),
            "weights": weights,
            "intercept": float(intercept_val),
            "scaler_mean": mean,
            "scaler_scale": scale,
            "mmr_lambda": min(0.95, max(0.35, float(hp.get("mmr_lambda", raw.get("mmr_lambda", 0.78))))),
            "exploration_rate": min(0.35, max(0.0, float(hp.get("exploration_rate", raw.get("exploration_rate", 0.15))))),
            "short_half_life_days": float(
                hp.get("short_half_life_days", raw.get("short_half_life_days", td.get("short_half_life_days", 14.0)))
            ),
            "long_half_life_days": float(
                hp.get("long_half_life_days", raw.get("long_half_life_days", td.get("long_half_life_days", 180.0)))
            ),
            "short_weight": float(
                hp.get("short_term_weight", hp.get("short_weight", raw.get("short_weight", td.get("short_weight", 0.65))))
            ),
            "long_weight": float(
                hp.get("long_term_weight", hp.get("long_weight", raw.get("long_weight", td.get("long_weight", 0.35))))
            ),
        }
        _weights_cache["mtime"] = mtime
        _weights_cache["data"] = parsed
        return parsed, "ranker_weights.json"


def _ts_to_seconds(ts: Any) -> float:
    if ts is None:
        return 0.0
    val = float(ts)
    if val >= 1e12:
        return val / 1000.0
    return val


def fetch_hot_items(cur, limit: int, exclude: Optional[set[str]] = None) -> list[dict]:
    exclude_list = list(exclude or [])
    cur.execute(
        f"SELECT {LIST_COLUMNS} FROM products p "
        "WHERE NOT (p.item_id = ANY(%s)) ORDER BY p.hot_score DESC LIMIT %s",
        (exclude_list, limit),
    )
    return cur.fetchall()


def fetch_pref_hot_items(
    cur, prefs: list[str], quota: int, exclude: Optional[set[str]] = None
) -> list[dict]:
    """按用户偏好子分类轮询抽取热门商品，并按 item_id 与规范化标题去重。"""
    if not prefs or quota <= 0:
        return []
    exclude_list = list(exclude or [])
    per_cat = math.ceil(quota / len(prefs)) + 4
    queues: list[tuple[str, list[dict]]] = []
    for cat in prefs:
        cur.execute(
            f"SELECT {LIST_COLUMNS} FROM products p "
            "WHERE p.sub_category = %s AND NOT (p.item_id = ANY(%s)) "
            "ORDER BY p.hot_score DESC LIMIT %s",
            (cat, exclude_list, per_cat),
        )
        queues.append((cat, cur.fetchall()))

    picked: list[dict] = []
    seen_ids: set[str] = set()
    seen_canon: set[str] = set()
    idx = 0
    while len(picked) < quota:
        progressed = False
        for cat, rows in queues:
            if idx < len(rows):
                progressed = True
                row = rows[idx]
                canon = canonical_title(row["title"]) or row["item_id"]
                if row["item_id"] not in seen_ids and canon not in seen_canon:
                    seen_ids.add(row["item_id"])
                    seen_canon.add(canon)
                    picked.append({**row, "_cat": cat})
                    if len(picked) >= quota:
                        break
        if not progressed:
            break
        idx += 1
    return picked


def _fetch_products_map(cur, item_ids: list[str]) -> dict[str, dict]:
    if not item_ids:
        return {}
    cur.execute(f"SELECT {LIST_COLUMNS} FROM products p WHERE p.item_id = ANY(%s)", (list(item_ids),))
    return {r["item_id"]: r for r in cur.fetchall()}


def _thompson_sample_items(
    cur,
    count: int,
    exclude_ids: set[str],
    exclude_canon: set[str],
    preferred_cats: Optional[list[str]] = None,
    avoid_cats: Optional[set[str]] = None,
    avoid_brands: Optional[set[str]] = None,
) -> list[dict]:
    """基于商品评分构建 Beta(alpha, beta) 后验采样高潜力探索商品。"""
    if count <= 0:
        return []
    exclude_list = list(exclude_ids)
    pool_size = max(40, count * 12)
    if preferred_cats:
        cur.execute(
            f"SELECT {LIST_COLUMNS} FROM products p "
            "WHERE p.avg_rating >= 4.2 AND p.rating_num BETWEEN 3 AND 120 "
            "AND p.sub_category = ANY(%s) AND NOT (p.item_id = ANY(%s)) "
            "ORDER BY p.hot_score DESC LIMIT %s",
            (preferred_cats, exclude_list, pool_size),
        )
        rows = cur.fetchall()
    else:
        rows = []

    if len(rows) < pool_size:
        cur.execute(
            f"SELECT {LIST_COLUMNS} FROM products p "
            "WHERE p.avg_rating >= 4.2 AND p.rating_num BETWEEN 3 AND 120 "
            "AND NOT (p.item_id = ANY(%s)) "
            "ORDER BY p.hot_score DESC LIMIT %s",
            (exclude_list, pool_size),
        )
        existing = {r["item_id"] for r in rows}
        for r in cur.fetchall():
            if r["item_id"] not in existing:
                rows.append(r)

    avoid_cats = avoid_cats or set()
    avoid_brands = avoid_brands or set()
    scored: list[tuple[float, dict]] = []
    for r in rows:
        cat = r.get("sub_category") or ""
        brand = r.get("brand") or ""
        if cat in avoid_cats or (brand and brand in avoid_brands):
            continue
        n_rev = max(1.0, float(r.get("rating_num") or 3))
        avg_r = min(5.0, max(1.0, float(r.get("avg_rating") or 4.2)))
        # Beta 后验：alpha = 1 + 正向等效次数, beta = 1 + 负向等效次数（缩放到合理方差以保留探索性）
        eff_n = min(n_rev, 40.0)
        alpha = 1.0 + eff_n * (avg_r / 5.0)
        beta = 1.0 + eff_n * max(0.05, 1.0 - avg_r / 5.0)
        sample = random.betavariate(alpha, beta)
        scored.append((sample, r))

    scored.sort(key=lambda kv: kv[0], reverse=True)
    picked: list[dict] = []
    seen_brands: set[str] = set()
    for _, r in scored:
        canon = canonical_title(r["title"]) or r["item_id"]
        if r["item_id"] in exclude_ids or canon in exclude_canon:
            continue
        brand = r.get("brand") or ""
        if brand and brand in seen_brands and len(scored) > count * 2:
            continue
        exclude_ids.add(r["item_id"])
        exclude_canon.add(canon)
        if brand:
            seen_brands.add(brand)
        picked.append(r)
        if len(picked) >= count:
            break
    return picked


def _compute_price_profile(
    pos_items: list[dict], hist_prods: dict[str, dict]
) -> tuple[Optional[float], float]:
    prices = []
    for h in pos_items:
        p = hist_prods.get(h["item_id"])
        if p and p.get("price") is not None and float(p["price"]) > 0:
            prices.append(float(p["price"]))
    if not prices:
        return None, 0.6
    prices.sort()
    mid = len(prices) // 2
    median_p = prices[mid] if len(prices) % 2 == 1 else (prices[mid - 1] + prices[mid]) / 2.0
    if len(prices) >= 4:
        q25 = prices[len(prices) // 4]
        q75 = prices[(3 * len(prices)) // 4]
        iqr_log = math.log1p(q75) - math.log1p(q25)
    else:
        iqr_log = 0.0
    spread = max(0.55, iqr_log * 1.2)
    return median_p, spread


def _price_affinity(price: Optional[float], median_p: Optional[float], spread: float) -> float:
    if median_p is None or price is None or price <= 0:
        return 0.5
    diff = abs(math.log1p(float(price)) - math.log1p(median_p))
    return math.exp(-(diff * diff) / (2.0 * spread * spread))


def _stage2_score(features: list[float], model: dict[str, Any]) -> float:
    weights = model["weights"]
    mean = model["scaler_mean"]
    scale = model["scaler_scale"]
    z = model["intercept"]
    for x, m, s, w in zip(features, mean, scale, weights):
        z += w * ((x - m) / s)
    z = max(-20.0, min(20.0, z))
    return 1.0 / (1.0 + math.exp(-z))


def _pair_redundancy(a: dict, b: dict) -> float:
    sim = 0.0
    if a.get("brand") and a["brand"] == b.get("brand"):
        sim += 0.42
    if a.get("sub_category") and a["sub_category"] == b.get("sub_category"):
        sim += 0.28
    tags_a = set(a.get("tags") or [])
    tags_b = set(b.get("tags") or [])
    if tags_a and tags_b:
        sim += 0.20 * (len(tags_a & tags_b) / len(tags_a | tags_b))
    tok_a = a.get("_tokens") or set()
    tok_b = b.get("_tokens") or set()
    if tok_a and tok_b:
        sim += 0.35 * (len(tok_a & tok_b) / len(tok_a | tok_b))
    return min(1.0, sim)


def _interleave_exploration(main_items: list[dict], explore_items: list[dict], limit: int) -> list[dict]:
    """将探索好物平稳穿插到推荐列表中（保留首位强个性化/热门体验）。"""
    if not explore_items:
        return main_items[:limit]
    result = list(main_items)
    positions = [4, 9, 14, 19]
    for idx, item in enumerate(explore_items):
        pos = positions[idx] if idx < len(positions) else len(result)
        pos = min(max(2, pos), len(result))
        result.insert(pos, item)
    return result[:limit]


def recommend_for_user(
    cur,
    user_id: str,
    limit: int = 12,
    prefs: Optional[list[str]] = None,
) -> dict[str, Any]:
    """执行完整两阶段个性化在线推荐（或冷启动/Thompson探索分支）。"""
    prefs = list(prefs or [])
    model, weights_source = load_ranker_weights()
    exploration_rate = model["exploration_rate"]
    mmr_lambda = model["mmr_lambda"]

    cur.execute(
        "SELECT item_id, rating::float8 AS rating, action_type, is_fav, timestamp "
        "FROM interactions WHERE user_id = %s ORDER BY timestamp DESC LIMIT 200",
        (user_id,),
    )
    history = cur.fetchall()
    interacted = {h["item_id"] for h in history}
    positives_all = [
        h for h in history
        if (h["rating"] is not None and h["rating"] >= POSITIVE_THRESHOLD)
        or h["is_fav"]
        or h["action_type"] == "purchase"
    ]
    negatives = [
        h for h in history
        if h["rating"] is not None and h["rating"] <= NEGATIVE_THRESHOLD and not h["is_fav"]
    ][:15]

    # ---------------- 冷启动分支 ----------------
    if not positives_all:
        seen_ids = set(interacted)
        seen_canon: set[str] = set()
        if prefs:
            quota = round(limit * 2 / 3)
            items: list[dict] = []
            for p in fetch_pref_hot_items(cur, prefs, quota, seen_ids):
                cat = p.pop("_cat")
                seen_ids.add(p["item_id"])
                seen_canon.add(canonical_title(p["title"]) or p["item_id"])
                items.append({
                    **p,
                    "reason": REASON_PREF.format(cat=cat),
                    "reason_tags": ["偏好分类", "热门精选"],
                    "rank_stage": "pref_hot",
                    "rec_score": None,
                })

            remaining = limit - len(items)
            n_explore = min(remaining, max(1, round(limit * exploration_rate))) if remaining > 0 else 0
            explore_rows = _thompson_sample_items(
                cur, n_explore, seen_ids, seen_canon, preferred_cats=prefs
            )
            for p in explore_rows:
                items.append({
                    **p,
                    "reason": REASON_EXPLORE,
                    "reason_tags": ["潜力探索", "口碑好物"],
                    "rank_stage": "thompson_explore",
                    "rec_score": None,
                })

            if len(items) < limit:
                for p in fetch_hot_items(cur, limit - len(items), seen_ids):
                    items.append({
                        **p,
                        "reason": REASON_COLD_START,
                        "reason_tags": ["全站热门"],
                        "rank_stage": "hot_fallback",
                        "rec_score": None,
                    })

            return {
                "is_cold_start": True,
                "cold_start_strategy": "preference_hot",
                "preferred_categories": prefs,
                "user_id": user_id,
                "based_on_count": 0,
                "items": items[:limit],
                "pipeline_info": {
                    "mode": "cold_start_preference",
                    "weights_source": weights_source,
                    "exploration_count": len(explore_rows),
                    "neg_suppressed_count": len(negatives),
                },
            }

        n_explore = max(1, round(limit * exploration_rate)) if limit >= 5 else 0
        n_hot = max(0, limit - n_explore)
        hot_rows = fetch_hot_items(cur, n_hot + 6, seen_ids)
        main_items: list[dict] = []
        for p in hot_rows:
            canon = canonical_title(p["title"]) or p["item_id"]
            if canon in seen_canon:
                continue
            seen_ids.add(p["item_id"])
            seen_canon.add(canon)
            main_items.append({
                **p,
                "reason": REASON_COLD_START,
                "reason_tags": ["全站热门", "高分口碑"],
                "rank_stage": "hot_fallback",
                "rec_score": None,
            })
            if len(main_items) >= n_hot:
                break

        explore_rows = _thompson_sample_items(cur, n_explore, seen_ids, seen_canon)
        explore_items = [
            {
                **p,
                "reason": REASON_EXPLORE,
                "reason_tags": ["潜力探索", "口碑好物"],
                "rank_stage": "thompson_explore",
                "rec_score": None,
            }
            for p in explore_rows
        ]
        items = _interleave_exploration(main_items, explore_items, limit)
        return {
            "is_cold_start": True,
            "cold_start_strategy": "global_hot",
            "preferred_categories": [],
            "user_id": user_id,
            "based_on_count": 0,
            "items": items,
            "pipeline_info": {
                "mode": "cold_start_global",
                "weights_source": weights_source,
                "exploration_count": len(explore_items),
                "neg_suppressed_count": len(negatives),
            },
        }

    # ---------------- 个性化两阶段推荐分支 ----------------
    pos_seeds = positives_all[:HISTORY_WINDOW]
    profile_ids = [h["item_id"] for h in positives_all[:40]] + [h["item_id"] for h in negatives]
    hist_prods = _fetch_products_map(cur, list(dict.fromkeys(profile_ids)))

    # 1) 时间衰减模式判断（真实时间差指数衰减 + 长短期融合；时间戳几乎相同时平滑退化序列衰减）
    ts_secs = [_ts_to_seconds(h.get("timestamp")) for h in pos_seeds if h.get("timestamp") is not None]
    t_ref = max(ts_secs) if ts_secs else time.time()
    t_min = min(ts_secs) if ts_secs else t_ref
    span_days = (t_ref - t_min) / 86400.0
    use_seq_fallback = len(pos_seeds) > 1 and span_days < 0.001

    short_hl = max(1.0, model["short_half_life_days"])
    long_hl = max(7.0, model["long_half_life_days"])
    w_short = model["short_weight"]
    w_long = model["long_weight"]

    seed_weights: list[tuple[dict, float, float, float]] = []
    for idx, h in enumerate(pos_seeds):
        if use_seq_fallback:
            d_short = 0.85 ** idx
            d_long = 0.97 ** idx
        else:
            dt_days = max(0.0, (t_ref - _ts_to_seconds(h.get("timestamp"))) / 86400.0)
            d_short = math.exp(-math.log(2.0) * dt_days / short_hl)
            d_long = math.exp(-math.log(2.0) * dt_days / long_hl)
        time_w = w_short * d_short + w_long * d_long
        short_ratio = (w_short * d_short) / max(time_w, 1e-9)
        pref_w = 5.0 if (h["is_fav"] or h["action_type"] == "purchase") else float(h["rating"] or 4.0)
        seed_weights.append((h, time_w, short_ratio, pref_w))

    # 2) 用户价格带、品类、品牌画像（含负反馈降权）
    median_price, price_spread = _compute_price_profile(positives_all[:40], hist_prods)
    cat_score: dict[str, float] = {}
    brand_score: dict[str, float] = {}
    for idx, h in enumerate(positives_all[:40]):
        p = hist_prods.get(h["item_id"])
        if not p:
            continue
        w = (0.94 ** idx) * (1.2 if (h["is_fav"] or h["action_type"] == "purchase") else 1.0)
        if p.get("sub_category"):
            cat_score[p["sub_category"]] = cat_score.get(p["sub_category"], 0.0) + w
        if p.get("brand"):
            brand_score[p["brand"]] = brand_score.get(p["brand"], 0.0) + w

    for c in prefs:
        cat_score[c] = cat_score.get(c, 0.0) + 0.8

    neg_cats: set[str] = set()
    neg_brands: set[str] = set()
    for h in negatives:
        p = hist_prods.get(h["item_id"])
        if not p:
            continue
        pen = max(0.5, 3.0 - float(h["rating"])) * 0.65
        if p.get("sub_category"):
            c = p["sub_category"]
            cat_score[c] = cat_score.get(c, 0.0) - pen
            if cat_score[c] < 0:
                neg_cats.add(c)
        if p.get("brand"):
            b = p["brand"]
            brand_score[b] = brand_score.get(b, 0.0) - pen * 1.2
            if brand_score[b] < 0:
                neg_brands.add(b)

    max_cat = max([v for v in cat_score.values() if v > 0], default=1.0) or 1.0
    max_brand = max([v for v in brand_score.values() if v > 0], default=1.0) or 1.0

    # 3) Stage-1 多路召回（相似邻居 + 负反馈邻居抑制 + 偏好分类/品牌补充）
    sim_ids = list(dict.fromkeys([h["item_id"] for h in pos_seeds] + [h["item_id"] for h in negatives]))
    cur.execute(
        "SELECT s.item_id, s.similar_items, p.title, COALESCE(p.title_zh, p.title) AS title_zh "
        "FROM item_similarity s JOIN products p ON p.item_id = s.item_id WHERE s.item_id = ANY(%s)",
        (sim_ids,),
    )
    sim_map = {r["item_id"]: r for r in cur.fetchall()}

    recall_raw: dict[str, float] = {}
    short_contrib: dict[str, float] = {}
    cf_backed: set[str] = set()
    best_src: dict[str, tuple[float, dict, str, str]] = {}

    for h, time_w, short_ratio, pref_w in seed_weights:
        entry = sim_map.get(h["item_id"])
        if not entry:
            continue
        for s in entry["similar_items"] or []:
            j = s.get("item_id")
            if not j or j in interacted:
                continue
            sim_val = float(s.get("score") or 0.0)
            contrib = pref_w * sim_val * time_w
            recall_raw[j] = recall_raw.get(j, 0.0) + contrib
            short_contrib[j] = short_contrib.get(j, 0.0) + contrib * short_ratio
            cf_backed.add(j)
            if j not in best_src or contrib > best_src[j][0]:
                best_src[j] = (contrib, h, entry["title_zh"], entry["title"])

    neg_penalties: dict[str, float] = {}
    for h in negatives:
        entry = sim_map.get(h["item_id"])
        if not entry:
            continue
        neg_w = max(0.5, 3.0 - float(h["rating"]))
        for s in entry["similar_items"] or []:
            j = s.get("item_id")
            if not j or j in interacted:
                continue
            pen = neg_w * float(s.get("score") or 0.0) * 0.85
            neg_penalties[j] = neg_penalties.get(j, 0.0) + pen

    for j, pen in neg_penalties.items():
        if j in recall_raw:
            recall_raw[j] -= pen

    # 从相似度召回保留 Top-65 正分候选，并补充品牌/子分类多路召回至 Top-80
    sim_sorted = sorted(
        [(j, sc) for j, sc in recall_raw.items() if sc > 0.01],
        key=lambda kv: kv[1],
        reverse=True,
    )[:65]
    candidate_ids = [j for j, _ in sim_sorted]
    cand_set = set(candidate_ids)

    top_pos_brands = [b for b, v in sorted(brand_score.items(), key=lambda kv: kv[1], reverse=True) if v > 0][:3]
    top_pos_cats = [c for c, v in sorted(cat_score.items(), key=lambda kv: kv[1], reverse=True) if v > 0][:3]
    if len(candidate_ids) < STAGE1_LIMIT and (top_pos_brands or top_pos_cats):
        need = STAGE1_LIMIT - len(candidate_ids)
        exclude_arr = list(interacted | cand_set)
        cur.execute(
            f"SELECT {LIST_COLUMNS} FROM products p "
            "WHERE NOT (p.item_id = ANY(%s)) "
            "AND ((%s::text[] <> '{}' AND p.brand = ANY(%s)) "
            "  OR (%s::text[] <> '{}' AND p.sub_category = ANY(%s))) "
            "ORDER BY p.hot_score DESC LIMIT %s",
            (exclude_arr, top_pos_brands, top_pos_brands, top_pos_cats, top_pos_cats, need + 10),
        )
        extra_prods = cur.fetchall()
    else:
        extra_prods = []

    prod_map = _fetch_products_map(cur, candidate_ids)
    for ep in extra_prods:
        eid = ep["item_id"]
        if eid not in prod_map and eid not in interacted:
            prod_map[eid] = ep
            candidate_ids.append(eid)
            cand_set.add(eid)
        if len(candidate_ids) >= STAGE1_LIMIT:
            break

    # 4) Stage-2 精排（8 维特征 + ranker_weights.json）
    max_recall = max((recall_raw.get(j, 0.0) for j in candidate_ids), default=1.0) or 1.0
    scored_candidates: list[dict] = []
    for j in candidate_ids:
        p = prod_map.get(j)
        if not p:
            continue
        avg_r = float(p.get("avg_rating") or 0.0)
        n_rev = int(p.get("rating_num") or 0)
        if avg_r < 3.0 and n_rev >= 5:
            continue

        raw_r = max(0.0, recall_raw.get(j, 0.0))
        f_recall = min(1.0, raw_r / max_recall) if raw_r > 0 else 0.15
        f_hot = min(1.0, max(0.0, (float(p.get("hot_score") or 0.0) - 2.5) / 2.5))
        f_rating_conf = (avg_r / 5.0) * min(1.0, math.log1p(n_rev) / math.log1p(100))
        f_price = _price_affinity(p.get("price"), median_price, price_spread)

        cat = p.get("sub_category") or ""
        raw_cat_aff = cat_score.get(cat, 0.0) / max_cat
        f_cat = max(-0.3, min(1.0, raw_cat_aff))

        brand = p.get("brand") or ""
        raw_brand_aff = (brand_score.get(brand, 0.0) / max_brand) if brand else 0.0
        f_brand = max(-0.3, min(1.0, raw_brand_aff))

        if raw_r > 0:
            f_short = min(1.0, max(0.0, short_contrib.get(j, 0.0) / raw_r))
        else:
            f_short = 0.35
        f_cf = 1.0 if j in cf_backed else 0.0

        feats = [f_recall, f_hot, f_rating_conf, f_price, max(0.0, f_cat), max(0.0, f_brand), f_short, f_cf]
        s2_score = _stage2_score(feats, model)
        # 对负反馈品牌/子分类施加轻度惩罚
        if f_brand < 0:
            s2_score *= 0.72
        if f_cat < 0:
            s2_score *= 0.85
        if j in neg_penalties:
            s2_score *= max(0.55, 1.0 - min(0.45, neg_penalties[j] * 0.15))

        if j in best_src:
            _, h_src, src_zh, src_en = best_src[j]
            if h_src["is_fav"]:
                reason = f"💡 因为您收藏了「{_short_title(src_zh, 20)}」"
                reason_en = f"💡 因为您收藏了「{_short_title(src_en, 22)}」"
            elif h_src["action_type"] == "purchase":
                reason = f"🛍️ 基于您购买的「{_short_title(src_zh, 20)}」为您搭配"
                reason_en = f"🛍️ 基于您购买的「{_short_title(src_en, 22)}」为您搭配"
            else:
                reason = f"💡 因为您给「{_short_title(src_zh, 20)}」打了 {h_src['rating']:g} 星"
                reason_en = f"💡 因为您给「{_short_title(src_en, 22)}」打了 {h_src['rating']:g} 星"
            based_on_id = h_src["item_id"]
        else:
            reason = REASON_PREF_FILL.format(cat=cat) if cat else REASON_FILL
            reason_en = reason
            based_on_id = None

        reason_tags: list[str] = []
        if f_cf > 0.5 and f_recall >= 0.40:
            reason_tags.append("强相似匹配")
        elif f_cf > 0.5:
            reason_tags.append("相似关联")
        if f_short >= 0.52 and f_cf > 0.5:
            reason_tags.append("近期兴趣")
        if median_price is not None and f_price >= 0.72:
            reason_tags.append("价格契合")
        if f_brand >= 0.30:
            reason_tags.append("品牌偏好")
        if f_cat >= 0.30 or cat in prefs:
            reason_tags.append("偏好分类")
        if not reason_tags:
            reason_tags.append("高分口碑")

        scored_candidates.append({
            **p,
            "reason": reason,
            "reason_en": reason_en,
            "reason_tags": reason_tags[:4],
            "rank_stage": "stage2_mmr",
            "rec_score": round(s2_score, 4),
            "based_on_item_id": based_on_id,
            "_stage2_score": s2_score,
            "_canon": canonical_title(p["title"]) or j,
            "_tokens": _title_tokens(p["title"]),
        })

    # 5) MMR 多样性重排 + 品牌/子分类打散 + 同款规格去重
    is_sparse = len(positives_all) < 10
    if is_sparse and limit >= 5 and exploration_rate > 0:
        n_explore = max(1, round(limit * exploration_rate))
    elif limit >= 10 and exploration_rate > 0:
        n_explore = 1
    else:
        n_explore = 0
    target_main = max(1, limit - n_explore)

    pool = list(scored_candidates)
    selected_main: list[dict] = []
    seen_canon: set[str] = set()
    brand_counts: dict[str, int] = {}
    cat_counts: dict[str, int] = {}
    max_per_cat = max(2, limit // 3)

    while pool and len(selected_main) < target_main:
        best_idx = -1
        best_mmr = -1e9
        for i, cand in enumerate(pool):
            canon = cand["_canon"]
            if canon in seen_canon:
                continue
            if not selected_main:
                mmr_val = cand["_stage2_score"]
            else:
                max_sim = max(_pair_redundancy(cand, sel) for sel in selected_main)
                b = cand.get("brand") or ""
                c = cand.get("sub_category") or ""
                crowd_pen = 0.0
                if b and brand_counts.get(b, 0) >= 2:
                    crowd_pen += 0.12 * brand_counts[b]
                if c and cat_counts.get(c, 0) >= max_per_cat:
                    crowd_pen += 0.08 * (cat_counts[c] - max_per_cat + 1)
                mmr_val = mmr_lambda * cand["_stage2_score"] - (1.0 - mmr_lambda) * max_sim - crowd_pen
            if mmr_val > best_mmr:
                best_mmr = mmr_val
                best_idx = i
        if best_idx < 0:
            break
        chosen = pool.pop(best_idx)
        seen_canon.add(chosen["_canon"])
        b = chosen.get("brand") or ""
        c = chosen.get("sub_category") or ""
        if b:
            brand_counts[b] = brand_counts.get(b, 0) + 1
        if c:
            cat_counts[c] = cat_counts.get(c, 0) + 1
        chosen.pop("_stage2_score", None)
        chosen.pop("_canon", None)
        chosen.pop("_tokens", None)
        selected_main.append(chosen)

    # 6) Thompson Sampling 高潜力探索混入
    used_ids = interacted | {it["item_id"] for it in selected_main}
    explore_items: list[dict] = []
    if n_explore > 0:
        exp_rows = _thompson_sample_items(
            cur,
            n_explore,
            used_ids,
            seen_canon,
            preferred_cats=prefs or top_pos_cats or None,
            avoid_cats=neg_cats,
            avoid_brands=neg_brands,
        )
        for p in exp_rows:
            exp_tags = ["潜力探索", "口碑好物"]
            if median_price is not None and _price_affinity(p.get("price"), median_price, price_spread) >= 0.72:
                exp_tags.append("价格契合")
            explore_items.append({
                **p,
                "reason": REASON_EXPLORE,
                "reason_tags": exp_tags,
                "rank_stage": "thompson_explore",
                "rec_score": None,
            })

    items = _interleave_exploration(selected_main, explore_items, limit)

    # 7) 兜底补齐（防止超稀疏长尾商品无邻居）
    if len(items) < limit and prefs:
        exclude = interacted | {it["item_id"] for it in items}
        for p in fetch_pref_hot_items(cur, prefs, limit - len(items), exclude):
            cat = p.pop("_cat")
            items.append({
                **p,
                "reason": REASON_PREF_FILL.format(cat=cat),
                "reason_tags": ["偏好分类", "热门精选"],
                "rank_stage": "pref_hot",
                "rec_score": None,
            })
    if len(items) < limit:
        exclude = interacted | {it["item_id"] for it in items}
        for p in fetch_hot_items(cur, limit - len(items), exclude):
            items.append({
                **p,
                "reason": REASON_FILL,
                "reason_tags": ["全站热门"],
                "rank_stage": "hot_fallback",
                "rec_score": None,
            })

    return {
        "is_cold_start": False,
        "cold_start_strategy": None,
        "preferred_categories": prefs,
        "user_id": user_id,
        "based_on_count": len(positives_all),
        "items": items[:limit],
        "pipeline_info": {
            "mode": "two_stage_mmr",
            "weights_source": weights_source,
            "stage1_candidates": len(candidate_ids),
            "stage2_scored": len(scored_candidates),
            "mmr_lambda": mmr_lambda,
            "exploration_count": len(explore_items),
            "neg_suppressed_count": len(negatives),
            "time_decay_mode": "sequence_fallback" if use_seq_fallback else "true_exp_short_long",
            "price_median": round(median_price, 2) if median_price is not None else None,
        },
    }
