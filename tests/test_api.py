"""
阶段三/四接口自测脚本：
  1. GET  /api/users/sample
  2. GET  /api/categories
  3. GET  /api/products/hot
  4. GET  /api/products/search
  5. GET  /api/recommend/user/cold_start_user（验证冷启动模式）
  6. POST /api/interactions（cold_start_user 给热门商品打 5 星）
  7. GET  /api/recommend/user/cold_start_user（验证切换为个性化推荐 + 打印前 3 个推荐商品及 reason）
  8. GET  /api/products/{item_id}?user_id=cold_start_user & GET /api/recommend/similar/{item_id}
  9. GET  /api/metrics、/api/users/browse、/api/dashboard/overview、/api/dashboard/similarity-sample
     GET  /api/users/cold_start_user/history
 10. DELETE /api/users/cold_start_user/interactions（测试结束后恢复冷启动状态，方便前端演示）
 11. 注册登录、偏好冷启动、写操作鉴权与注销清理闭环（test_auth_flow）
"""
import secrets
import sys
import requests

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_URL = "http://127.0.0.1:8000"


def hr(title: str):
    print("\n" + "=" * 95)
    print(title)
    print("=" * 95)


def check(res: requests.Response, label: str):
    assert res.status_code == 200, f"[{label}] HTTP {res.status_code}: {res.text}"
    return res.json()


def main():
    # 先确保 cold_start_user 处于初始无行为状态
    requests.delete(f"{BASE_URL}/api/users/cold_start_user/interactions", timeout=10)

    hr("1. 测试 GET / (前端首页 HTML)")
    r_home = requests.get(f"{BASE_URL}/", timeout=10)
    assert r_home.status_code == 200 and "智选电商" in r_home.text
    print(f"  STATUS 200 OK, 页面长度: {len(r_home.text):,} 字符")

    hr("2. 测试 GET /api/users/sample & GET /api/categories")
    users = check(requests.get(f"{BASE_URL}/api/users/sample", timeout=10), "users/sample")
    print(f"  返回测试用户数: {len(users)}")
    print(f"  首位冷启动账号: {users[0]}")
    print(f"  首位活跃真用户: {users[1]}")

    cats_res = requests.get(f"{BASE_URL}/api/categories", timeout=10)
    cats = check(cats_res, "categories")
    assert "max-age=300" in cats_res.headers.get("Cache-Control", "")
    cats_ref_res = requests.get(f"{BASE_URL}/api/categories?refresh=true", timeout=10)
    assert cats_ref_res.status_code == 200 and "no-cache" in cats_ref_res.headers.get("Cache-Control", "")
    print(f"  派生美妆子分类 ({len(cats)} 个): " + ", ".join(f"{c['name']}({c['count']})" for c in cats))

    hr("3. 测试 GET /api/products/hot?limit=12")
    hot = check(requests.get(f"{BASE_URL}/api/products/hot?limit=12", timeout=10), "products/hot")
    print(f"  返回热门商品数: {len(hot)}")
    assert all(p.get("title_zh") for p in hot), "期望热门商品均包含中文标题 title_zh"
    for i, p in enumerate(hot[:3], 1):
        print(f"  Top {i}: [{p['item_id']}] hot={p['hot_score']:.4f} | {p['sub_category']} | 中文: {p['title_zh']} | 英文: {p['title'][:50]}")

    hr("4. 测试 GET /api/recommend/user/cold_start_user (冷启动验证)")
    rec_before = check(
        requests.get(f"{BASE_URL}/api/recommend/user/cold_start_user?limit=12", timeout=10),
        "recommend/cold_start",
    )
    assert rec_before["is_cold_start"] is True, "期望 is_cold_start == True"
    assert "pipeline_info" in rec_before, "期望返回 pipeline_info"
    assert all(isinstance(it.get("reason_tags"), list) and it.get("rank_stage") for it in rec_before["items"])
    print(f"  is_cold_start = {rec_before['is_cold_start']}, 返回商品数 = {len(rec_before['items'])}, "
          f"pipeline={rec_before['pipeline_info']}")
    print(f"  首条推荐: [{rec_before['items'][0]['item_id']}] {rec_before['items'][0]['title'][:55]}")
    print(f"  首条理由: {rec_before['items'][0]['reason']} | tags={rec_before['items'][0]['reason_tags']}")

    target_item = hot[0]
    hr(f"5. 测试 POST /api/interactions (cold_start_user 给 [{target_item['item_id']}] 打 5.0 星 + 负反馈抑制)")
    post_res = check(
        requests.post(
            f"{BASE_URL}/api/interactions",
            json={
                "user_id": "cold_start_user",
                "item_id": target_item["item_id"],
                "rating": 5.0,
                "action_type": "rate",
            },
            timeout=10,
        ),
        "post/interactions",
    )
    print(f"  正反馈写入成功: {post_res}")
    neg_item = hot[1]
    check(
        requests.post(
            f"{BASE_URL}/api/interactions",
            json={
                "user_id": "cold_start_user",
                "item_id": neg_item["item_id"],
                "rating": 1.0,
                "action_type": "rate",
            },
            timeout=10,
        ),
        "post/interactions_neg",
    )

    hr("6. 再次请求 GET /api/recommend/user/cold_start_user (验证两阶段精排 + MMR + 负反馈抑制)")
    rec_after = check(
        requests.get(f"{BASE_URL}/api/recommend/user/cold_start_user?limit=12", timeout=10),
        "recommend/personalized",
    )
    assert rec_after["is_cold_start"] is False, "期望 is_cold_start == False"
    assert rec_after["pipeline_info"]["neg_suppressed_count"] >= 1, "期望触发负反馈抑制"
    rec_ids = {it["item_id"] for it in rec_after["items"]}
    assert neg_item["item_id"] not in rec_ids and target_item["item_id"] not in rec_ids
    print(f"  is_cold_start = {rec_after['is_cold_start']}, based_on_count = {rec_after['based_on_count']}, "
          f"pipeline={rec_after['pipeline_info']}")
    print("  前 3 个个性化推荐商品及可解释理由:")
    for i, item in enumerate(rec_after["items"][:3], 1):
        print(f"    #{i} [{item['item_id']}] rec_score={item['rec_score']} stage={item['rank_stage']} | {item['title'][:60]}")
        print(f"       reason: {item['reason']} | tags={item['reason_tags']}")

    hr("7. 测试商品详情、相似推荐、搜索与用户足迹接口")
    detail = check(
        requests.get(
            f"{BASE_URL}/api/products/{target_item['item_id']}?user_id=cold_start_user", timeout=10
        ),
        "product/detail",
    )
    print(f"  商品详情: [{detail['item_id']}] user_rating={detail['user_rating']}, user_action={detail['user_action']}")

    sim = check(
        requests.get(f"{BASE_URL}/api/recommend/similar/{target_item['item_id']}?limit=6", timeout=10),
        "recommend/similar",
    )
    print(f"  看了又看返回 {len(sim['items'])} 件，首件匹配度: {sim['items'][0]['score']*100:.1f}% - {sim['items'][0]['title'][:55]}")

    srch = check(
        requests.get(f"{BASE_URL}/api/products/search?q=lotion&category=护肤&limit=24", timeout=10),
        "products/search",
    )
    print(f"  英文搜索 q='lotion' & category='护肤' 总命中 total={srch['total']} 件，当前页返回 {srch['count']} 件")

    srch_zh = check(
        requests.get(f"{BASE_URL}/api/products/search?q=身体乳&limit=12", timeout=10),
        "products/search_zh",
    )
    assert srch_zh["total"] > 0 and srch_zh["items"], "期望中文搜索 q='身体乳' 命中中文标题商品"
    print(f"  中文搜索 q='身体乳' 总命中 total={srch_zh['total']} 件，首件: {srch_zh['items'][0]['title_zh']}")

    srch_flt = check(
        requests.get(f"{BASE_URL}/api/products/search?min_rating=4.5&min_price=5&max_price=30&limit=12", timeout=10),
        "products/search_filters",
    )
    assert srch_flt["total"] > 0 and srch_flt["items"]
    for p in srch_flt["items"]:
        assert p["avg_rating"] >= 4.5 and p["price"] is not None and 5 <= p["price"] <= 30, f"筛选越界: {p}"
    print(f"  星级与价格区间筛选 (rating>=4.5, $5~$30): 命中 {srch_flt['total']} 件，本页 {len(srch_flt['items'])} 件均达标")

    srch_syn = check(
        requests.get(f"{BASE_URL}/api/products/search?q=防晒&has_price=true&limit=5", timeout=10),
        "products/search_synonym_cursor",
    )
    assert srch_syn["total"] > 0 and srch_syn["synonyms_used"], f"期望同义词扩展命中: {srch_syn}"
    assert all(p["price"] is not None and p["price"] > 0 for p in srch_syn["items"])
    assert "brand" in srch_syn["items"][0] and "tags" in srch_syn["items"][0] and "image_ok" in srch_syn["items"][0]
    if srch_syn["next_cursor"]:
        srch_p2 = check(
            requests.get(
                f"{BASE_URL}/api/products/search?q=防晒&has_price=true&limit=5&skip_count=1&cursor={srch_syn['next_cursor']}",
                timeout=10,
            ),
            "products/search_cursor_page2",
        )
        assert srch_p2["total"] is None, "skip_count=1 时 total 应为 None"
        p1_ids = {p["item_id"] for p in srch_syn["items"]}
        p2_ids = {p["item_id"] for p in srch_p2["items"]}
        assert not (p1_ids & p2_ids), "游标翻页不应出现重复商品"
    print(f"  同义词+游标分页: synonyms_used={srch_syn['synonyms_used']}, total={srch_syn['total']}")

    suggest = check(
        requests.get(f"{BASE_URL}/api/products/suggest?q=serum&limit=5", timeout=10),
        "products/suggest",
    )
    assert suggest["query"] == "serum" and len(suggest["products"]) <= 5
    print(f"  搜索联想 suggest('serum'): products={len(suggest['products'])}, brands={len(suggest['brands'])}")

    facets_res = requests.get(f"{BASE_URL}/api/products/facets", timeout=15)
    facets = check(facets_res, "products/facets")
    assert "max-age=300" in facets_res.headers.get("Cache-Control", "")
    assert facets["brands"] and facets["tags"], "期望 facets 返回品牌与功效标签列表"
    top_brand = facets["brands"][0]["name"]
    top_tag = facets["tags"][0]["name"]
    srch_facet = check(
        requests.get(f"{BASE_URL}/api/products/search?brand={top_brand}&tag={top_tag}&limit=5", timeout=10),
        "products/search_brand_tag",
    )
    for p in srch_facet["items"]:
        assert p["brand"] == top_brand and top_tag in p["tags"]
    print(f"  分面筛选 facets: brands={len(facets['brands'])}, tags={len(facets['tags'])}, "
          f"示例({top_brand}+{top_tag})命中 {srch_facet['total']} 件")

    batch_ids = ",".join(p["item_id"] for p in hot[:3])
    batch = check(requests.get(f"{BASE_URL}/api/products/batch?ids={batch_ids}", timeout=10), "products/batch")
    assert [p["item_id"] for p in batch["items"]] == [p["item_id"] for p in hot[:3]]
    over_batch = requests.get(f"{BASE_URL}/api/products/batch?ids=" + ",".join(f"X{i}" for i in range(9)), timeout=10)
    assert over_batch.status_code == 422
    print(f"  批量查询 /api/products/batch: 3件按序返回，超8件拦截 HTTP {over_batch.status_code}")

    rstats = check(
        requests.get(f"{BASE_URL}/api/products/{target_item['item_id']}/rating-stats", timeout=10),
        "products/rating-stats",
    )
    assert set(rstats["histogram"].keys()) == {"5", "4", "3", "2", "1"}
    print(f"  评分分布统计: total={rstats['total_ratings']}, avg={rstats['avg_rating']}, hist={rstats['histogram']}")

    showcase_res = requests.get(f"{BASE_URL}/api/home/beauty-showcase", headers={"Accept-Encoding": "gzip"}, timeout=15)
    showcase = check(showcase_res, "home/beauty-showcase")
    assert showcase_res.headers.get("Content-Encoding") == "gzip", "期望 GZipMiddleware 对大响应体开启 gzip"
    assert "max-age=300" in showcase_res.headers.get("Cache-Control", "")
    assert len(showcase["quad_cards"]) == 6 and len(showcase["dept_cards"]) == 4 and len(showcase["shelves"]) == 2
    assert all(len(c["items"]) == 4 for c in showcase["quad_cards"])
    assert all(len(s["items"]) == 12 for s in showcase["shelves"])
    print(f"  首页美妆橱窗聚合: quad_cards={len(showcase['quad_cards'])}, dept_cards={len(showcase['dept_cards'])}, shelves={len(showcase['shelves'])}, gzip=OK")

    rnd_user = check(
        requests.get(f"{BASE_URL}/api/users/random?tier=medium", timeout=10),
        "users/random",
    )
    print(f"  随机抽取中活跃用户: {rnd_user}")

    usr_srch = check(
        requests.get(f"{BASE_URL}/api/users/search?q=User_AE2&limit=5", timeout=10),
        "users/search",
    )
    print(f"  搜索用户 q='User_AE2' 返回 {len(usr_srch)} 名用户，首位: {usr_srch[0] if usr_srch else None}")

    metrics_res = requests.get(f"{BASE_URL}/api/metrics?refresh=true", timeout=10)
    metrics = check(metrics_res, "metrics")
    assert any("ils" in m and "pop_bias" in m for m in metrics["metrics"]), "期望 /api/metrics 包含 ils 与 pop_bias 字段"
    print(f"  离线评测接口 /api/metrics 返回 {len(metrics['metrics'])} 条算法消融记录，评测人数: {metrics['eval_users']}")

    browse = check(
        requests.get(f"{BASE_URL}/api/users/browse?offset=0&limit=5", timeout=30),
        "users/browse",
    )
    assert len(browse["items"]) == 5 and browse["has_more"]
    print(f"  全库用户分页浏览: total={browse['total']:,}，has_more={browse['has_more']}")

    dash = check(
        requests.get(f"{BASE_URL}/api/dashboard/overview", timeout=120),
        "dashboard/overview",
    )
    rows = {t["name"]: t["rows"] for t in dash["tables"]}
    assert rows["products"] > 0 and rows["item_similarity"] > 0
    assert sum(b["count"] for b in dash["activity"]) == rows["users"]
    assert "brand_coverage" in dash and "tag_coverage" in dash and "orders_count" in dash
    assert dash["categories"] and "avg_price" in dash["categories"][0]
    print(f"  数据全景: {rows}，brand={dash['brand_coverage']:.1%}，tag={dash['tag_coverage']:.1%}，"
          f"orders={dash['orders_count']}，邻居同类比例 {dash['similarity']['same_category_ratio']:.1%}")

    sample = check(
        requests.get(f"{BASE_URL}/api/dashboard/similarity-sample", timeout=30),
        "dashboard/similarity-sample",
    )
    assert sample["neighbors"] and all(n["item_id"] != sample["base"]["item_id"] for n in sample["neighbors"])
    assert len(sample["neighbors"]) <= 20
    print(f"  相似度样例(默认至多20): {sample['base']['title'][:45]} → 返回 {len(sample['neighbors'])} 个邻居")

    hist = check(
        requests.get(f"{BASE_URL}/api/users/cold_start_user/history", timeout=10),
        "user/history",
    )
    print(f"  cold_start_user 足迹条数: {hist['total']}，最新一条时间戳: {hist['items'][0]['timestamp']}")

    hr("8. 重置 cold_start_user 测试账号（恢复为 0 条行为，方便前端演示冷启动）")
    rst = check(
        requests.delete(f"{BASE_URL}/api/users/cold_start_user/interactions", timeout=10),
        "reset/cold_start_user",
    )
    print(f"  重置结果: {rst}")

    test_auth_flow()
    test_v3_dual_track_behaviors()


def test_v3_dual_track_behaviors():
    hr("10. 测试 v3.0 显式 + 隐式多行为双轨融合引擎（pv/cart/dislike/去抖/调权）")
    uid = "cold_start_user"
    try:
        # 1) 重置 cold_start_user，确保进入纯冷启动
        check(requests.delete(f"{BASE_URL}/api/users/{uid}/interactions", timeout=10), "v3/reset_start")
        rec0 = check(requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10), "v3/cold_start")
        assert rec0["is_cold_start"] is True, "重置后应处于冷启动"

        hot = check(requests.get(f"{BASE_URL}/api/products/hot?limit=6", timeout=10), "v3/hot_seeds")
        item_a, item_b = hot[0]["item_id"], hot[1]["item_id"]

        # 2) 上报 1 次初始 pv(dwell_ms=0) + 30s 内 Beacon 回写 dwell_ms=15000（验证去重合并）
        ev1 = check(
            requests.post(
                f"{BASE_URL}/api/behaviors",
                json={"user_id": uid, "item_id": item_a, "behavior_type": "pv", "dwell_ms": 0, "session_id": "s_test"},
                timeout=10,
            ),
            "v3/pv_open",
        )
        # 模拟 sendBeacon text/plain 批量上报
        beacon_res = requests.post(
            f"{BASE_URL}/api/behaviors/batch",
            data=f'{{"events":[{{"user_id":"{uid}","item_id":"{item_a}","behavior_type":"pv","dwell_ms":15000,"session_id":"s_test"}}]}}',
            headers={"Content-Type": "text/plain;charset=UTF-8"},
            timeout=10,
        )
        assert beacon_res.status_code == 200 and beacon_res.json()["accepted"] == 1, f"Beacon 上报失败: {beacon_res.text}"

        # 3) 校验行为漏斗摘要：应合并为 1 条有效 pv 且 dwell_ms=15000
        summ = check(requests.get(f"{BASE_URL}/api/users/{uid}/behavior-summary?days=30", timeout=10), "v3/summary_pv")
        assert summ["funnel"]["pv"] == 1 and summ["funnel"]["effective_pv"] == 1, f"30s 内 pv 应合并为 1 条有效浏览: {summ}"
        assert summ["avg_pv_dwell_ms"] >= 15000
        print(f"  [1] 详情页 pv + Beacon 停留合并通过: pv={summ['funnel']['pv']}, eff_pv={summ['funnel']['effective_pv']}, dwell={summ['avg_pv_dwell_ms']}ms")

        # 4) 零评分秒破冷启动：仅靠 1 次深度浏览即触发双轨个性化 + 实时会话脉冲
        rec_pv = check(requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10), "v3/rec_after_pv")
        assert rec_pv["is_cold_start"] is False, "深度浏览后应立即退出冷启动"
        assert rec_pv["pipeline_info"]["session_boost_active"] is True
        assert rec_pv["pipeline_info"]["implicit_seed_count"] >= 1
        assert any(it["reason"].startswith("👀") for it in rec_pv["items"]), f"期望出现 👀 浏览推荐理由: {[it['reason'] for it in rec_pv['items'][:3]]}"
        print(f"  [2] 零评分秒破冷启动通过: mode={rec_pv['pipeline_info']['mode']}, 首条理由={rec_pv['items'][0]['reason']}")

        # 5) 再为 item_b 上报 cart，验证加购强意图（权重 3.0）与在线权重覆盖参数
        check(
            requests.post(
                f"{BASE_URL}/api/behaviors",
                json={"user_id": uid, "item_id": item_b, "behavior_type": "cart", "session_id": "s_test"},
                timeout=10,
            ),
            "v3/cart_event",
        )
        rec_cart = check(
            requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12&w_pv=0.5&w_cart=5.0", timeout=10),
            "v3/rec_after_cart_weighted",
        )
        assert rec_cart["pipeline_info"]["behavior_weights"]["cart"] == 5.0
        assert rec_cart["pipeline_info"]["behavior_weights"]["pv"] == 0.5
        assert any(it["reason"].startswith("🛒") for it in rec_cart["items"]), "期望加购高权重下出现 🛒 推荐理由"
        print(f"  [3] 加购意图与在线权重调优通过: weights={rec_cart['pipeline_info']['behavior_weights']}, 首条={rec_cart['items'][0]['reason']}")

        # 6) 一键不感兴趣 (dislike) 屏蔽 + 撤销闭环
        target_dislike = rec_cart["items"][0]["item_id"]
        check(
            requests.post(
                f"{BASE_URL}/api/behaviors",
                json={"user_id": uid, "item_id": target_dislike, "behavior_type": "dislike", "session_id": "s_test"},
                timeout=10,
            ),
            "v3/dislike",
        )
        rec_dis = check(requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10), "v3/rec_after_dislike")
        assert target_dislike not in {it["item_id"] for it in rec_dis["items"]}, "不感兴趣商品必须立即屏蔽"
        assert rec_dis["pipeline_info"]["dislike_suppressed_count"] >= 1
        undo = check(
            requests.delete(f"{BASE_URL}/api/behaviors/dislike/{target_dislike}?user_id={uid}", timeout=10),
            "v3/undo_dislike",
        )
        assert undo["removed"] == 1
        print(f"  [4] 一键不感兴趣屏蔽与撤销闭环通过: disliked={target_dislike}, removed={undo['removed']}")

        # 7) Dashboard 全站行为漏斗字段校验
        dash_v3 = check(requests.get(f"{BASE_URL}/api/dashboard/overview?refresh=true", timeout=120), "v3/dashboard_behaviors")
        assert "behaviors" in dash_v3 and dash_v3["behaviors"]["total"] >= 2
        print(f"  [5] Dashboard 行为漏斗聚合通过: {dash_v3['behaviors']['funnel']}")
    finally:
        # 恢复 cold_start_user 干净状态，确保下次演示从 0 开始
        rst = check(requests.delete(f"{BASE_URL}/api/users/{uid}/interactions", timeout=10), "v3/reset_cleanup")
        rec_clean = check(requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=6", timeout=10), "v3/verify_clean")
        assert rec_clean["is_cold_start"] is True, "清理后应恢复冷启动状态"
        print(f"  [6] 清理恢复冷启动通过: deleted_behaviors={rst.get('deleted_behaviors', 0)}")


def test_auth_flow():
    hr("9. 测试注册登录、偏好冷启动、权限收紧与注销清理闭环")
    login_name = f"autotest_{secrets.token_hex(3)}"
    password = "PassWord_123"
    token = None
    headers = {}

    try:
        # 1) check-username
        chk = check(
            requests.get(f"{BASE_URL}/api/auth/check-username?login_name={login_name}", timeout=10),
            "auth/check-username",
        )
        assert chk["valid"] is True and chk["available"] is True, f"预期用户名可用: {chk}"
        print(f"  [1] check-username({login_name}): {chk}")

        # 2) 注册（偏好：护肤）
        reg = check(
            requests.post(
                f"{BASE_URL}/api/auth/register",
                json={
                    "login_name": login_name,
                    "password": password,
                    "nickname": f"测试美妆达人_{login_name[-4:]}",
                    "preferred_categories": ["护肤"],
                },
                timeout=10,
            ),
            "auth/register",
        )
        token = reg["token"]
        user = reg["user"]
        uid = user["user_id"]
        headers = {"Authorization": f"Bearer {token}"}
        assert user["preferred_categories"] == ["护肤"]
        print(f"  [2] register 成功: user_id={uid}, prefs={user['preferred_categories']}")

        # 3) 重复注册返回 409
        dup_res = requests.post(
            f"{BASE_URL}/api/auth/register",
            json={"login_name": login_name.upper(), "password": password, "preferred_categories": []},
            timeout=10,
        )
        assert dup_res.status_code == 409, f"预期重复注册 409，实际 {dup_res.status_code}: {dup_res.text}"
        print(f"  [3] 重复注册拦截: HTTP {dup_res.status_code}")

        # 4) 错误密码 401，正确密码 200
        bad_login = requests.post(
            f"{BASE_URL}/api/auth/login",
            json={"login_name": login_name, "password": "wrong_password"},
            timeout=10,
        )
        assert bad_login.status_code == 401, f"预期错误密码 401，实际 {bad_login.status_code}"
        ok_login = check(
            requests.post(
                f"{BASE_URL}/api/auth/login",
                json={"login_name": login_name, "password": password},
                timeout=10,
            ),
            "auth/login",
        )
        token = ok_login["token"]
        headers = {"Authorization": f"Bearer {token}"}
        print(f"  [4] 登录校验: 错误密码 401，正确密码 200")

        # 5) /api/auth/me
        me = check(requests.get(f"{BASE_URL}/api/auth/me", headers=headers, timeout=10), "auth/me")
        assert me["user_id"] == uid and me["preferred_categories"] == ["护肤"]
        print(f"  [5] /api/auth/me 校验通过: username={me['username']}, prefs={me['preferred_categories']}")

        # 6) 偏好冷启动推荐
        rec_cs = check(
            requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10),
            "recommend/pref_cold_start",
        )
        assert rec_cs["is_cold_start"] is True
        assert rec_cs["cold_start_strategy"] == "preference_hot"
        assert len(rec_cs["items"]) == 12
        for it in rec_cs["items"][:8]:
            assert it["sub_category"] == "护肤", f"预期前 8 条为护肤，实际: {it['sub_category']}"
            assert it["reason"].startswith("🎯"), f"预期 🎯 理由，实际: {it['reason']}"
        print(f"  [6] 偏好冷启动通过: strategy={rec_cs['cold_start_strategy']}, 首条={rec_cs['items'][0]['sub_category']} | {rec_cs['items'][0]['reason']}")

        # 7) 无 token 写入注册用户行为 -> 403
        target_item_id = rec_cs["items"][0]["item_id"]
        no_tok_post = requests.post(
            f"{BASE_URL}/api/interactions",
            json={"user_id": uid, "item_id": target_item_id, "rating": 5.0, "action_type": "rate"},
            timeout=10,
        )
        assert no_tok_post.status_code == 403, f"预期无 token 写注册用户返回 403，实际 {no_tok_post.status_code}"
        print(f"  [7] 未携带令牌写入注册用户拦截: HTTP {no_tok_post.status_code}")

        # 8) 带 token 打 5 星 -> 200
        tok_post = check(
            requests.post(
                f"{BASE_URL}/api/interactions",
                headers=headers,
                json={"user_id": uid, "item_id": target_item_id, "rating": 5.0, "action_type": "rate"},
                timeout=10,
            ),
            "auth/post_interaction",
        )
        assert tok_post["interaction_count"] == 1
        print(f"  [8] 携带令牌打分成功: item_id={target_item_id}, count={tok_post['interaction_count']}")

        # 9) 推荐切换为个性化
        rec_pers = check(
            requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10),
            "recommend/auth_personalized",
        )
        assert rec_pers["is_cold_start"] is False and rec_pers["based_on_count"] == 1
        print(f"  [9] 个性化推荐切换成功: is_cold_start={rec_pers['is_cold_start']}, 首条理由={rec_pers['items'][0]['reason']}")

        # 10) 带 token 重置本人行为 -> 200，回到冷启动
        rst_me = check(
            requests.delete(f"{BASE_URL}/api/users/{uid}/interactions", headers=headers, timeout=10),
            "auth/reset_interactions",
        )
        assert rst_me["interaction_count"] == 0
        rec_back = check(
            requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10),
            "recommend/back_to_cold_start",
        )
        assert rec_back["is_cold_start"] is True
        print(f"  [10] 本人重置行为成功: deleted={rst_me['deleted']}, 已恢复冷启动")

        # 11) 修改偏好为 ["彩妆", "香水香氛"]
        upd_pref = check(
            requests.put(
                f"{BASE_URL}/api/auth/preferences",
                headers=headers,
                json={"preferred_categories": ["彩妆", "香水香氛"]},
                timeout=10,
            ),
            "auth/preferences",
        )
        assert upd_pref["preferred_categories"] == ["彩妆", "香水香氛"]
        rec_new_pref = check(
            requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10),
            "recommend/new_prefs",
        )
        pref_items = [it for it in rec_new_pref["items"] if it["reason"].startswith("🎯")]
        assert pref_items and all(it["sub_category"] in {"彩妆", "香水香氛"} for it in pref_items)
        print(f"  [11] 修改偏好并校验冷启动: prefs={upd_pref['preferred_categories']}, 🎯 条数={len(pref_items)}")

        # 12) 不带 token 访问 /api/auth/me -> 401
        no_tok_me = requests.get(f"{BASE_URL}/api/auth/me", timeout=10)
        assert no_tok_me.status_code == 401, f"预期无 token 访问 /me 返回 401，实际 {no_tok_me.status_code}"
        print(f"  [12] 无令牌访问 /me 拦截: HTTP {no_tok_me.status_code}")

        # 12.1) 个人资料与密码修改
        prof = check(
            requests.put(
                f"{BASE_URL}/api/auth/profile",
                headers=headers,
                json={"nickname": f"新昵称_{login_name[-4:]}"},
                timeout=10,
            ),
            "auth/profile",
        )
        assert prof["username"] == f"新昵称_{login_name[-4:]}"
        bad_pw = requests.put(
            f"{BASE_URL}/api/auth/password",
            headers=headers,
            json={"old_password": "wrong_old_pw", "new_password": "NewPassword_456"},
            timeout=10,
        )
        assert bad_pw.status_code == 400
        ok_pw = check(
            requests.put(
                f"{BASE_URL}/api/auth/password",
                headers=headers,
                json={"old_password": password, "new_password": "NewPassword_456"},
                timeout=10,
            ),
            "auth/password",
        )
        assert ok_pw["success"] is True
        relogin = check(
            requests.post(
                f"{BASE_URL}/api/auth/login",
                json={"login_name": login_name, "password": "NewPassword_456"},
                timeout=10,
            ),
            "auth/relogin_new_pw",
        )
        token = relogin["token"]
        headers = {"Authorization": f"Bearer {token}"}
        print(f"  [12.1] 资料与密码修改闭环通过: nickname={prof['username']}")

        # 12.2) 云端购物车同步 / 增删改
        hot2 = check(requests.get(f"{BASE_URL}/api/products/hot?limit=2", timeout=10), "hot_for_cart")
        synced = check(
            requests.post(
                f"{BASE_URL}/api/cart/sync",
                headers=headers,
                json={"items": [{"item_id": hot2[0]["item_id"], "qty": 1}, {"item_id": hot2[1]["item_id"], "qty": 2}]},
                timeout=10,
            ),
            "cart/sync",
        )
        assert len(synced["items"]) == 2
        upd_cart = check(
            requests.put(
                f"{BASE_URL}/api/cart/{hot2[0]['item_id']}",
                headers=headers,
                json={"qty": 3},
                timeout=10,
            ),
            "cart/put",
        )
        assert any(i["item_id"] == hot2[0]["item_id"] and i["qty"] == 3 for i in upd_cart["items"])
        del_cart_item = check(
            requests.put(
                f"{BASE_URL}/api/cart/{hot2[1]['item_id']}",
                headers=headers,
                json={"qty": 0},
                timeout=10,
            ),
            "cart/delete_item",
        )
        assert len(del_cart_item["items"]) == 1
        print(f"  [12.2] 云端购物车同步与改量/删除通过: 剩余 {len(del_cart_item['items'])} 件")

        # 12.3) 收货地址簿 CRUD
        a1 = check(
            requests.post(
                f"{BASE_URL}/api/addresses",
                headers=headers,
                json={"label": "公司", "recipient": "测试用户", "region": "中国大陆", "detail": "海淀区测试路1号", "phone": "13800000000"},
                timeout=10,
            ),
            "addresses/create_1",
        )
        assert a1["is_default"] is True
        a2 = check(
            requests.post(
                f"{BASE_URL}/api/addresses",
                headers=headers,
                json={"label": "家", "recipient": "测试收件人", "region": "中国大陆", "detail": "朝阳区测试路2号", "is_default": True},
                timeout=10,
            ),
            "addresses/create_2",
        )
        assert a2["is_default"] is True
        a1_upd = check(
            requests.put(
                f"{BASE_URL}/api/addresses/{a1['id']}",
                headers=headers,
                json={"label": "学校", "recipient": "测试同学", "region": "中国大陆", "detail": "学院路3号", "is_default": False},
                timeout=10,
            ),
            "addresses/update",
        )
        assert a1_upd["label"] == "学校"
        addrs = check(requests.get(f"{BASE_URL}/api/addresses", headers=headers, timeout=10), "addresses/list")
        assert len(addrs["items"]) == 2
        check(requests.delete(f"{BASE_URL}/api/addresses/{a1['id']}", headers=headers, timeout=10), "addresses/delete")
        print(f"  [12.3] 地址簿 CRUD 通过: 保留默认地址 id={a2['id']}")

        # 12.4) 模拟订单结算 + 购物车清空 + v3.0 buy 隐式解耦回流（不再伪造 rating=5.0）
        order_res = check(
            requests.post(
                f"{BASE_URL}/api/orders",
                headers=headers,
                json={"address_id": a2["id"]},
                timeout=10,
            ),
            "orders/create",
        )
        assert order_res["status"] == "已支付" and order_res["item_count"] == 3
        cart_after_order = check(requests.get(f"{BASE_URL}/api/cart", headers=headers, timeout=10), "cart/after_order")
        assert len(cart_after_order["items"]) == 0, "下单后购物车应自动清空"
        orders_list = check(requests.get(f"{BASE_URL}/api/orders", headers=headers, timeout=10), "orders/list")
        assert any(o["order_id"] == order_res["order_id"] and len(o["items"]) == 1 for o in orders_list["items"])
        hist_after = check(requests.get(f"{BASE_URL}/api/users/{uid}/history", timeout=10), "history/after_order")
        bought_row = next((it for it in hist_after["items"] if it["item_id"] == hot2[0]["item_id"]), None)
        assert bought_row is not None and bought_row["user_action"] == "purchase", f"足迹应包含已购商品: {hist_after['items']}"
        assert bought_row["user_rating"] is None, f"v3.0 解耦要求下单不再伪造 5.0 评分，实际: {bought_row['user_rating']}"
        prod_after_buy = check(
            requests.get(f"{BASE_URL}/api/products/{hot2[0]['item_id']}?user_id={uid}", timeout=10),
            "product/after_buy_no_fake_rating",
        )
        assert prod_after_buy["user_rating"] is None, "下单后商品详情页应保持未评分状态"

        # 验证已购商品打 1 星差评时，负反馈护栏优先覆盖正向 buy 信号
        check(
            requests.post(
                f"{BASE_URL}/api/interactions",
                headers=headers,
                json={"user_id": uid, "item_id": hot2[0]["item_id"], "rating": 1.0, "action_type": "rate"},
                timeout=10,
            ),
            "auth/low_rating_after_buy",
        )
        rec_after_neg = check(
            requests.get(f"{BASE_URL}/api/recommend/user/{uid}?limit=12", timeout=10),
            "recommend/neg_override_buy",
        )
        assert rec_after_neg["pipeline_info"]["neg_suppressed_count"] >= 1
        assert hot2[0]["item_id"] not in {it["item_id"] for it in rec_after_neg["items"]}
        print(f"  [12.4] 订单解耦与低分覆盖护栏通过: order_id={order_res['order_id']}, user_rating=None, 1星差评成功触发负反馈抑制")

        # 13) DELETE /api/auth/me 注销并验证旧 token 失效
        del_me = check(requests.delete(f"{BASE_URL}/api/auth/me", headers=headers, timeout=10), "auth/delete_me")
        assert del_me["success"] is True
        after_del_me = requests.get(f"{BASE_URL}/api/auth/me", headers=headers, timeout=10)
        assert after_del_me.status_code == 401, f"预期注销后访问 /me 返回 401，实际 {after_del_me.status_code}"
        token = None
        print(f"  [13] 注销清理成功并确认令牌失效: HTTP {after_del_me.status_code}")
    finally:
        if token and headers:
            requests.delete(f"{BASE_URL}/api/auth/me", headers=headers, timeout=10)


if __name__ == "__main__":
    main()
