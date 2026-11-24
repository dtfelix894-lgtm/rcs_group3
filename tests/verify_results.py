"""
阶段一/二与全栈升级结果验证：
  1. 10 张数据库表记录数、pg_trgm 扩展与冷启动账号检查
  2. 商品属性治理覆盖率（title_zh / brand / tags / image_ok）
  3. hot_score Top-5 热门商品
  4. 随机抽取 1 个有交互记录的热门商品，打印其 Top-5 相似商品
  5. 相似度覆盖率统计、ranker_weights.json 校验与 eval_results K=10 消融对比表
"""
import json
import os
import sys

import psycopg2

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config


def hr(title: str):
    print("\n" + "=" * 100)
    print(title)
    print("=" * 100)


def main():
    conn = psycopg2.connect(**config.get_db_params())
    cur = conn.cursor()

    hr("1. 各表记录数、pg_trgm 扩展与冷启动账号检查")
    tables = (
        "products",
        "users",
        "user_accounts",
        "interactions",
        "item_similarity",
        "eval_results",
        "user_cart",
        "user_addresses",
        "orders",
        "order_items",
    )
    for t in tables:
        cur.execute(f"SELECT COUNT(*) FROM {t}")
        print(f"  {t:<18} {cur.fetchone()[0]:>10,}")

    cur.execute("SELECT extversion FROM pg_extension WHERE extname = 'pg_trgm'")
    ext_row = cur.fetchone()
    print(f"  pg_trgm 扩展     : {ext_row[0] if ext_row else '未安装'}")

    cur.execute("SELECT username FROM users WHERE user_id = %s", (config.COLD_START_USER_ID,))
    row = cur.fetchone()
    cur.execute("SELECT COUNT(*) FROM interactions WHERE user_id = %s", (config.COLD_START_USER_ID,))
    print(
        f"  冷启动账号       : {config.COLD_START_USER_ID} / {row[0] if row else '不存在'}，"
        f"交互数 = {cur.fetchone()[0]}"
    )

    hr("2. 商品属性治理覆盖率（title_zh / brand / tags / image_ok）")
    cur.execute("""
        SELECT
            COUNT(*) AS total,
            COUNT(*) FILTER (WHERE COALESCE(title_zh, '') <> '') AS zh_cnt,
            COUNT(*) FILTER (WHERE COALESCE(brand, '') <> '') AS brand_cnt,
            COUNT(*) FILTER (WHERE COALESCE(array_length(tags, 1), 0) > 0) AS tag_cnt,
            COUNT(*) FILTER (WHERE COALESCE(image_ok, TRUE)) AS img_cnt
        FROM products
    """)
    total, zh_cnt, brand_cnt, tag_cnt, img_cnt = cur.fetchone()
    denom = max(total, 1)
    print(f"  title_zh 汉化覆盖 : {zh_cnt:,}/{total:,} ({zh_cnt / denom:.2%})")
    print(f"  brand 品牌覆盖    : {brand_cnt:,}/{total:,} ({brand_cnt / denom:.2%})")
    print(f"  tags 功效覆盖     : {tag_cnt:,}/{total:,} ({tag_cnt / denom:.2%})")
    print(f"  image_ok 可用标记 : {img_cnt:,}/{total:,} ({img_cnt / denom:.2%})")

    hr("3. hot_score Top-5 热门商品")
    cur.execute("""
        SELECT item_id, COALESCE(title_zh, title), COALESCE(brand, ''), avg_rating, rating_num, hot_score
        FROM products ORDER BY hot_score DESC LIMIT 5
    """)
    print(f"  {'item_id':<12}{'avg':>6}{'num':>8}{'hot':>9}  {'brand':<14} title")
    for iid, title, brand, avg, num, hot in cur.fetchall():
        print(f"  {iid:<12}{float(avg):>6.2f}{num:>8}{float(hot):>9.4f}  {(brand or '-'):<14} {title[:55]}")

    hr("4. 随机抽取一个有交互记录的热门商品，查看 Top-5 相似商品")
    cur.execute("""
        WITH hot AS (
            SELECT p.item_id FROM products p
            WHERE EXISTS (SELECT 1 FROM interactions i WHERE i.item_id = p.item_id)
              AND EXISTS (SELECT 1 FROM item_similarity s WHERE s.item_id = p.item_id)
            ORDER BY p.hot_score DESC LIMIT 100
        )
        SELECT item_id FROM hot ORDER BY random() LIMIT 1
    """)
    target = cur.fetchone()[0]
    cur.execute("""
        SELECT p.item_id, COALESCE(p.title_zh, p.title), COALESCE(p.brand, ''), p.hot_score,
               (SELECT COUNT(*) FROM interactions i WHERE i.item_id = p.item_id)
        FROM products p WHERE p.item_id = %s
    """, (target,))
    iid, title, brand, hot, n_inter = cur.fetchone()
    print(f"  目标商品: [{iid}] ({brand or '无品牌'}) {title}")
    print(f"  hot_score={float(hot):.4f}, 交互数={n_inter}\n")

    cur.execute("""
        SELECT e.ord, e.elem->>'item_id', (e.elem->>'score')::float,
               COALESCE(p.title_zh, p.title), COALESCE(p.brand, '')
        FROM item_similarity s
        CROSS JOIN LATERAL jsonb_array_elements(s.similar_items) WITH ORDINALITY AS e(elem, ord)
        JOIN products p ON p.item_id = e.elem->>'item_id'
        WHERE s.item_id = %s
        ORDER BY e.ord LIMIT 5
    """, (target,))
    print(f"  {'#':<3}{'item_id':<12}{'score':>8}  {'brand':<14} title")
    for ord_, sid, score, stitle, sbrand in cur.fetchall():
        print(f"  {ord_:<3}{sid:<12}{score:>8.4f}  {(sbrand or '-'):<14} {stitle[:60]}")

    hr("5. 相似度覆盖率、离线精排权重校验与 K=10 消融对比表")
    cur.execute("""
        SELECT COUNT(*),
               AVG(jsonb_array_length(similar_items)),
               (SELECT COUNT(*) FROM products)
        FROM item_similarity
    """)
    n_sim, avg_len, n_prod = cur.fetchone()
    print(f"  相似度覆盖率  : {n_sim:,}/{n_prod:,} = {n_sim / max(n_prod, 1):.2%}")
    print(f"  平均相似邻居数: {float(avg_len or 0):.2f}")

    weights_path = os.path.join(config.DATA_DIR, "ranker_weights.json")
    if os.path.isfile(weights_path):
        with open(weights_path, "r", encoding="utf-8") as f:
            rw = json.load(f)
        feats = rw.get("features", [])
        wts = rw.get("weights", [])
        assert len(feats) == 8 and len(wts) == 8, f"ranker_weights 特征/权重长度异常: {len(feats)}/{len(wts)}"
        print(f"  ranker_weights: 合法 (version={rw.get('version')}, trained_at={rw.get('trained_at')}, 特征数={len(feats)})")
    else:
        print(f"  [警告] 未找到 {weights_path}")

    cur.execute("""
        SELECT algorithm, hit_rate::float8, ndcg::float8, mrr::float8,
               coverage::float8, novelty::float8, hit_rate_high::float8,
               ils::float8, pop_bias::float8
        FROM eval_results
        WHERE k = 10
        ORDER BY hit_rate ASC, ndcg ASC
    """)
    eval_rows = cur.fetchall()
    print("\n  K=10 离线消融对比:")
    print(f"  {'Algorithm':<12} {'HR@10':>8} {'NDCG@10':>8} {'MRR@10':>8} {'Cov@10':>8} {'Nov':>7} {'HR_High':>8} {'ILS':>8} {'PopBias':>8}")
    for alg, hr10, ndcg10, mrr10, cov10, nov10, hr_h, ils10, pop10 in eval_rows:
        ils_s = f"{ils10:.4f}" if ils10 is not None else "-"
        pop_s = f"{pop10:.2f}" if pop10 is not None else "-"
        print(
            f"  {alg:<12} {hr10*100:>7.2f}% {ndcg10*100:>7.2f}% {mrr10*100:>7.2f}% "
            f"{cov10*100:>7.2f}% {nov10:>6.2f}b {hr_h*100:>7.2f}% {ils_s:>8} {pop_s:>8}"
        )

    cur.close()
    conn.close()


if __name__ == "__main__":
    main()
