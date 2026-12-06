"""
阶段三：FastAPI 后端服务

启动：uvicorn app.main:app --host 127.0.0.1 --port 8000
访问：http://127.0.0.1:8000/

接口一览（注意：固定路径必须注册在参数化路径之前）
  GET    /                                   前端首页 static/index.html
  POST   /api/auth/register                  新用户注册（含可选兴趣偏好，签发 Bearer 令牌）
  POST   /api/auth/login                     账号密码登录（含限流，签发 Bearer 令牌）
  GET    /api/auth/me                        校验令牌并返回当前登录用户信息
  PUT    /api/auth/preferences               更新当前登录用户的兴趣偏好分类
  GET    /api/auth/check-username            实时检查登录名合法性与可用性
  DELETE /api/auth/me                        注销当前登录账号（级联清理测试账号数据）
  GET    /api/users/sample                   分层预设体验账号列表（冷启动 + 高/中/低活跃用户）
  GET    /api/users/browse                   全库用户分页浏览 / 关键词检索（支持 offset 懒加载）
  GET    /api/users/random                   从全库 41 万真实用户中随机抽取体验账号（支持按活跃度分层）
  GET    /api/users/search                   按 user_id 或昵称搜索全库任意用户
  GET    /api/categories                     商品数量前 15 的子分类
  GET    /api/home/beauty-showcase           首页美妆橱窗聚合数据（4列分类卡片 + 横向货架，进程内缓存）
  GET    /api/products/hot                   贝叶斯热门榜单
  GET    /api/products/search                关键词 + 分类 + 星级 + 价格 + 排序 + 分页搜索（含总命中数 total）
  GET    /api/products/{item_id}             商品详情 + 当前用户评分/收藏状态
  GET    /api/recommend/similar/{item_id}    看了又看（混合相似度 + 同类热门兜底）
  GET    /api/recommend/user/{user_id}       实时个性化推荐 + 可解释理由（含冷启动分支与同名规格去重）
  POST   /api/interactions                   打分 / 收藏 / 取消收藏
  GET    /api/users/{user_id}/history        用户足迹与收藏
  DELETE /api/users/{user_id}/interactions   重置测试账号（仅限冷启动测试账号）
  GET    /api/dashboard/overview             数据全景看板（四表规模、分类、稀疏度、评分、相似度质量，进程内缓存）
  GET    /api/dashboard/similarity-sample    单商品离线 Top-K 相似邻居样例
  GET    /api/metrics                        推荐系统离线评测与消融实验指标（Leave-Last-One-Out）
"""
import base64
import json
import math
import os
import random
import re
import secrets
import sys
import threading
import time
from contextlib import contextmanager
from decimal import Decimal
from typing import Literal, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from psycopg2 import errors as pg_errors
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
from pydantic import BaseModel, Field

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config
from app.auth import (
    LOGIN_NAME_RE,
    check_login_rate_limit,
    clear_login_failures,
    create_token,
    ensure_auth_schema,
    get_optional_user_id,
    hash_password,
    record_login_failure,
    require_user_id,
    validate_login_name,
    validate_nickname,
    validate_password,
    validate_preferences,
    validate_profile_nickname,
    verify_password,
)
from app.recommender import (
    DEFAULT_BEHAVIOR_WEIGHTS,
    LIST_COLUMNS,
    POSITIVE_THRESHOLD,
    fetch_hot_items,
    recommend_for_user,
)

STATIC_DIR = config.STATIC_DIR
EVAL_JSON_PATH = os.path.join(config.DATA_DIR, "eval_results.json")

RESETTABLE_USERS = {config.COLD_START_USER_ID}  # 允许被重置的测试账号
CACHE_TTL_SECONDS = 300  # 5 分钟进程内缓存

app = FastAPI(title="智选电商 · 个性化推荐系统", version="3.0.0")
app.add_middleware(GZipMiddleware, minimum_size=500)
_pool: Optional[ThreadedConnectionPool] = None
_pool_lock = threading.Lock()
_auth_schema_ready = False
_auth_schema_lock = threading.Lock()
_behavior_schema_ready = False
_behavior_schema_lock = threading.Lock()
_ttl_caches: dict[str, dict] = {}
_ttl_lock = threading.Lock()


def _get_cached_or_build(cache_key: str, refresh: bool, response: Response, builder, ttl: int = CACHE_TTL_SECONDS):
    now = time.time()
    with _ttl_lock:
        entry = _ttl_caches.get(cache_key)
        if entry and not refresh and (now - entry["at"]) < ttl:
            response.headers["Cache-Control"] = f"public, max-age={ttl}"
            return entry["data"]
        data = builder()
        _ttl_caches[cache_key] = {"at": time.time(), "data": data}
    response.headers["Cache-Control"] = "no-cache" if refresh else f"public, max-age={ttl}"
    return data


# ----------------------------------------------------------------------------
# 基础设施：连接池 / 类型转换
# ----------------------------------------------------------------------------
def _ensure_pool() -> ThreadedConnectionPool:
    """按需创建连接池，避免 Vercel 冷启动时因数据库不可达导致整站 500。"""
    global _pool
    if _pool is not None:
        return _pool
    with _pool_lock:
        if _pool is None:
            _pool = ThreadedConnectionPool(minconn=1, maxconn=10, **config.get_db_params())
    return _pool


def _ensure_auth() -> None:
    """进程内首次访问认证表时幂等确保 user_accounts 已建表。"""
    global _auth_schema_ready
    if _auth_schema_ready:
        return
    with _auth_schema_lock:
        if not _auth_schema_ready:
            with get_cursor(commit=True) as cur:
                ensure_auth_schema(cur)
            _auth_schema_ready = True


def _ensure_behaviors() -> None:
    """进程内首次访问行为流表时幂等确保 user_behaviors 存在且 interactions.rating 允许为空。"""
    global _behavior_schema_ready
    if _behavior_schema_ready:
        return
    with _behavior_schema_lock:
        if not _behavior_schema_ready:
            with get_cursor(commit=True) as cur:
                cur.execute(
                    """
                    ALTER TABLE interactions ALTER COLUMN rating DROP NOT NULL;
                    CREATE TABLE IF NOT EXISTS user_behaviors (
                        id BIGSERIAL PRIMARY KEY,
                        user_id VARCHAR(64) NOT NULL,
                        item_id VARCHAR(32) NOT NULL,
                        behavior_type VARCHAR(16) NOT NULL CHECK (behavior_type IN ('pv', 'fav', 'cart', 'buy', 'dislike')),
                        dwell_ms INT NOT NULL DEFAULT 0 CHECK (dwell_ms >= 0),
                        session_id VARCHAR(64) DEFAULT '',
                        meta JSONB DEFAULT '{}'::jsonb,
                        created_at BIGINT NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS idx_user_behaviors_uid_time
                        ON user_behaviors (user_id, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_user_behaviors_uid_type_time
                        ON user_behaviors (user_id, behavior_type, created_at DESC);
                    CREATE INDEX IF NOT EXISTS idx_user_behaviors_item_type
                        ON user_behaviors (item_id, behavior_type);
                    """
                )
            _behavior_schema_ready = True


def _record_behavior(
    cur,
    user_id: str,
    item_id: str,
    behavior_type: str,
    dwell_ms: int = 0,
    session_id: str = "",
    meta: Optional[dict] = None,
    ts: Optional[int] = None,
) -> dict:
    """写入一条隐式行为事件（对 30s 内 pv 与 60s 内 cart 做合并去抖，防止事件表刷爆）。"""
    ts_val = ts if ts is not None else now_ms()
    dwell = max(0, min(3_600_000, int(dwell_ms or 0)))
    sess = (session_id or "").strip()[:64]
    meta_json = json.dumps(meta or {}, ensure_ascii=False)

    if behavior_type == "pv":
        cur.execute(
            """
            SELECT id, dwell_ms FROM user_behaviors
            WHERE user_id = %s AND item_id = %s AND behavior_type = 'pv'
              AND created_at >= %s
            ORDER BY created_at DESC LIMIT 1
            """,
            (user_id, item_id, ts_val - 30_000),
        )
        prev = cur.fetchone()
        if prev:
            merged_dwell = max(int(prev["dwell_ms"] or 0), dwell)
            cur.execute(
                """
                UPDATE user_behaviors
                SET dwell_ms = %s, created_at = %s,
                    session_id = CASE WHEN %s <> '' THEN %s ELSE session_id END
                WHERE id = %s
                RETURNING id, behavior_type, dwell_ms, created_at
                """,
                (merged_dwell, ts_val, sess, sess, prev["id"]),
            )
            return cur.fetchone()
    elif behavior_type == "cart":
        cur.execute(
            """
            SELECT id FROM user_behaviors
            WHERE user_id = %s AND item_id = %s AND behavior_type = 'cart'
              AND created_at >= %s
            ORDER BY created_at DESC LIMIT 1
            """,
            (user_id, item_id, ts_val - 60_000),
        )
        prev = cur.fetchone()
        if prev:
            cur.execute(
                "UPDATE user_behaviors SET created_at = %s WHERE id = %s "
                "RETURNING id, behavior_type, dwell_ms, created_at",
                (ts_val, prev["id"]),
            )
            return cur.fetchone()
    elif behavior_type == "dislike":
        cur.execute(
            """
            SELECT id FROM user_behaviors
            WHERE user_id = %s AND item_id = %s AND behavior_type = 'dislike'
            ORDER BY created_at DESC LIMIT 1
            """,
            (user_id, item_id),
        )
        prev = cur.fetchone()
        if prev:
            cur.execute(
                "UPDATE user_behaviors SET created_at = %s, meta = %s::jsonb WHERE id = %s "
                "RETURNING id, behavior_type, dwell_ms, created_at",
                (ts_val, meta_json, prev["id"]),
            )
            return cur.fetchone()

    cur.execute(
        """
        INSERT INTO user_behaviors (user_id, item_id, behavior_type, dwell_ms, session_id, meta, created_at)
        VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s)
        RETURNING id, behavior_type, dwell_ms, created_at
        """,
        (user_id, item_id, behavior_type, dwell, sess, meta_json, ts_val),
    )
    return cur.fetchone()


@app.on_event("shutdown")
def _shutdown():
    if _pool:
        _pool.closeall()


@contextmanager
def get_cursor(commit: bool = False):
    pool = _ensure_pool()
    conn = pool.getconn()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            yield cur
        if commit:
            conn.commit()
        else:
            conn.rollback()  # 结束只读事务，避免连接处于 idle in transaction
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)


def to_native(obj):
    """递归将 Decimal 转为 float，保证 JSON 可序列化（SQL 中已尽量 ::float8，此处兜底）。"""
    if isinstance(obj, Decimal):
        return float(obj)
    if isinstance(obj, dict):
        return {k: to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_native(v) for v in obj]
    return obj


def escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def short_title(title: str, n: int = 22) -> str:
    return title if len(title) <= n else title[:n] + "..."


def now_ms() -> int:
    # 与历史数据保持一致：毫秒级时间戳
    return int(time.time() * 1000)


def user_tier_label(n: int, is_cold_account: bool = False) -> str:
    if is_cold_account:
        return "🌱 新用户冷启动"
    if n >= 50:
        return "🔥 高活跃用户 (≥50条)"
    if n >= 10:
        return "✨ 中活跃用户 (10~49条)"
    return "🌿 低活跃长尾 (1~9条)"


def fetch_hot(cur, limit: int, exclude: Optional[set] = None) -> list:
    return fetch_hot_items(cur, limit, exclude)


def get_account(cur, user_id: str) -> Optional[dict]:
    cur.execute(
        "SELECT user_id, login_name, password_hash, preferred_categories, created_at, last_login_at "
        "FROM user_accounts WHERE user_id = %s",
        (user_id,),
    )
    return cur.fetchone()


def account_payload(cur, user_id: str) -> Optional[dict]:
    _ensure_behaviors()
    cur.execute(
        """
        SELECT u.user_id, u.username, a.login_name,
               COALESCE(a.preferred_categories, '{}') AS preferred_categories,
               a.created_at
        FROM users u
        JOIN user_accounts a ON a.user_id = u.user_id
        WHERE u.user_id = %s
        """,
        (user_id,),
    )
    row = cur.fetchone()
    if not row:
        return None
    created_at = row["created_at"].isoformat() if row["created_at"] else None
    cnt = interaction_count(cur, user_id)
    return to_native({
        "user_id": row["user_id"],
        "login_name": row["login_name"],
        "username": row["username"],
        "preferred_categories": list(row["preferred_categories"] or []),
        "interaction_count": cnt,
        "created_at": created_at,
        "is_registered": True,
        "is_cold_start_account": False,
        "group": "🙋 我的账号",
    })


def fetch_products_by_ids(cur, ids: list) -> dict:
    if not ids:
        return {}
    cur.execute(f"SELECT {LIST_COLUMNS} FROM products p WHERE p.item_id = ANY(%s)", (list(ids),))
    return {r["item_id"]: r for r in cur.fetchall()}


def user_exists(cur, user_id: str) -> bool:
    cur.execute("SELECT 1 FROM users WHERE user_id = %s", (user_id,))
    return cur.fetchone() is not None


def interaction_count(cur, user_id: str) -> int:
    _ensure_behaviors()
    cur.execute(
        """
        SELECT COUNT(DISTINCT item_id) AS n FROM (
            SELECT item_id FROM interactions WHERE user_id = %s
            UNION ALL
            SELECT item_id FROM user_behaviors WHERE user_id = %s AND behavior_type <> 'dislike'
        ) t
        """,
        (user_id, user_id),
    )
    return cur.fetchone()["n"]


# ----------------------------------------------------------------------------
# 首页
# ----------------------------------------------------------------------------
@app.get("/", include_in_schema=False)
def index():
    return FileResponse(
        os.path.join(STATIC_DIR, "index.html"),
        headers={"Cache-Control": "no-cache, must-revalidate"},
    )


# ----------------------------------------------------------------------------
# 账号与认证
# ----------------------------------------------------------------------------
class RegisterIn(BaseModel):
    login_name: str
    password: str
    nickname: Optional[str] = None
    preferred_categories: list[str] = Field(default_factory=list)


class LoginIn(BaseModel):
    login_name: str
    password: str


class PreferencesIn(BaseModel):
    preferred_categories: list[str] = Field(default_factory=list)


@app.post("/api/auth/register")
def auth_register(body: RegisterIn):
    _ensure_auth()
    login_name = validate_login_name(body.login_name)
    password = validate_password(body.password)
    nickname = validate_nickname(body.nickname, login_name)
    prefs = validate_preferences(body.preferred_categories)
    pw_hash = hash_password(password)

    with get_cursor(commit=True) as cur:
        cur.execute("SELECT 1 FROM user_accounts WHERE LOWER(login_name) = LOWER(%s)", (login_name,))
        if cur.fetchone():
            raise HTTPException(409, "该用户名已被注册")
        user_id = "u_" + secrets.token_hex(8)
        try:
            cur.execute("INSERT INTO users (user_id, username) VALUES (%s, %s)", (user_id, nickname))
            cur.execute(
                """
                INSERT INTO user_accounts (user_id, login_name, password_hash, preferred_categories, last_login_at)
                VALUES (%s, %s, %s, %s, NOW())
                """,
                (user_id, login_name, pw_hash, prefs),
            )
        except pg_errors.UniqueViolation:
            raise HTTPException(409, "该用户名已被注册")
        user = account_payload(cur, user_id)

    _dashboard_cache["at"] = 0.0
    return {"token": create_token(user_id), "user": user}


@app.post("/api/auth/login")
def auth_login(body: LoginIn, request: Request):
    _ensure_auth()
    ip = request.client.host if request.client else "unknown"
    login_name = (body.login_name or "").strip()
    check_login_rate_limit(ip, login_name)

    with get_cursor(commit=True) as cur:
        cur.execute(
            "SELECT user_id, password_hash FROM user_accounts WHERE LOWER(login_name) = LOWER(%s)",
            (login_name,),
        )
        acc = cur.fetchone()
        if not acc or not verify_password(body.password or "", acc["password_hash"]):
            record_login_failure(ip, login_name)
            raise HTTPException(401, "用户名或密码错误")

        clear_login_failures(ip, login_name)
        cur.execute("UPDATE user_accounts SET last_login_at = NOW() WHERE user_id = %s", (acc["user_id"],))
        user = account_payload(cur, acc["user_id"])

    return {"token": create_token(acc["user_id"]), "user": user}


@app.get("/api/auth/me")
def auth_me(auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    with get_cursor() as cur:
        user = account_payload(cur, auth_uid)
    if not user:
        raise HTTPException(401, "账号不存在或登录已失效")
    return user


class ProfileIn(BaseModel):
    nickname: str


class PasswordIn(BaseModel):
    old_password: str
    new_password: str


@app.put("/api/auth/preferences")
def auth_update_preferences(body: PreferencesIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    prefs = validate_preferences(body.preferred_categories)
    with get_cursor(commit=True) as cur:
        cur.execute(
            "UPDATE user_accounts SET preferred_categories = %s WHERE user_id = %s",
            (prefs, auth_uid),
        )
        if cur.rowcount == 0:
            raise HTTPException(401, "账号不存在或登录已失效")
        user = account_payload(cur, auth_uid)
    return user


@app.put("/api/auth/profile")
def auth_update_profile(body: ProfileIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    nickname = validate_profile_nickname(body.nickname)
    with get_cursor(commit=True) as cur:
        if not get_account(cur, auth_uid):
            raise HTTPException(401, "账号不存在或登录已失效")
        cur.execute("UPDATE users SET username = %s WHERE user_id = %s", (nickname, auth_uid))
        user = account_payload(cur, auth_uid)
    return user


@app.put("/api/auth/password")
def auth_update_password(body: PasswordIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    new_pw = validate_password(body.new_password)
    new_hash = hash_password(new_pw)
    with get_cursor(commit=True) as cur:
        acc = get_account(cur, auth_uid)
        if not acc:
            raise HTTPException(401, "账号不存在或登录已失效")
        if not verify_password(body.old_password or "", acc["password_hash"]):
            raise HTTPException(400, "原密码不正确")
        cur.execute(
            "UPDATE user_accounts SET password_hash = %s WHERE user_id = %s",
            (new_hash, auth_uid),
        )
    return {"success": True, "message": "密码修改成功"}


@app.get("/api/auth/check-username")
def auth_check_username(login_name: str = Query("", max_length=64)):
    _ensure_auth()
    name = login_name.strip()
    if not LOGIN_NAME_RE.match(name):
        return {"available": False, "valid": False}
    with get_cursor() as cur:
        cur.execute("SELECT 1 FROM user_accounts WHERE LOWER(login_name) = LOWER(%s)", (name,))
        exists = cur.fetchone() is not None
    return {"available": not exists, "valid": True}


@app.delete("/api/auth/me")
def auth_delete_me(auth_uid: str = Depends(require_user_id)):
    """注销当前登录账号（级联清理 users/user_accounts/interactions/user_behaviors/购物车/地址/订单，便于测试清理）。"""
    _ensure_auth()
    _ensure_behaviors()
    with get_cursor(commit=True) as cur:
        if not get_account(cur, auth_uid):
            raise HTTPException(401, "账号不存在或登录已失效")
        cur.execute("DELETE FROM user_behaviors WHERE user_id = %s", (auth_uid,))
        cur.execute("DELETE FROM user_cart WHERE user_id = %s", (auth_uid,))
        cur.execute("DELETE FROM user_addresses WHERE user_id = %s", (auth_uid,))
        cur.execute("DELETE FROM orders WHERE user_id = %s", (auth_uid,))
        cur.execute("DELETE FROM users WHERE user_id = %s", (auth_uid,))
    _dashboard_cache["at"] = 0.0
    return {"success": True, "user_id": auth_uid}


# ----------------------------------------------------------------------------
# 用户（含分层示例、随机抽样、全库搜索）
# ----------------------------------------------------------------------------
@app.get("/api/users/sample")
def users_sample():
    """返回覆盖 4 个活跃度层级的代表性演示账号（共 16 个），支撑不同稀疏度下的推荐对比。"""
    with get_cursor() as cur:
        cur.execute(
            "SELECT u.user_id, u.username, "
            "(SELECT COUNT(*) FROM interactions i WHERE i.user_id = u.user_id) AS interaction_count "
            "FROM users u WHERE u.user_id = %s",
            (config.COLD_START_USER_ID,),
        )
        cold = cur.fetchone()

        # 一次性按互动频次分层抽样高/中/低活跃代表用户
        cur.execute(
            """
            WITH counts AS (
                SELECT user_id, COUNT(*) AS n
                FROM interactions
                WHERE user_id <> %s
                GROUP BY user_id
            ),
            high_tier AS (
                SELECT user_id, n FROM counts WHERE n >= 50 ORDER BY n DESC LIMIT 5
            ),
            mid_tier AS (
                SELECT user_id, n FROM counts WHERE n BETWEEN 10 AND 49 ORDER BY n DESC, user_id LIMIT 5
            ),
            low_tier AS (
                SELECT user_id, n FROM counts WHERE n BETWEEN 2 AND 9 ORDER BY n DESC, user_id LIMIT 5
            ),
            combined AS (
                SELECT * FROM high_tier
                UNION ALL
                SELECT * FROM mid_tier
                UNION ALL
                SELECT * FROM low_tier
            )
            SELECT c.user_id, u.username, c.n AS interaction_count
            FROM combined c JOIN users u USING (user_id)
            ORDER BY c.n DESC, c.user_id
            """,
            (config.COLD_START_USER_ID,),
        )
        tiered_rows = cur.fetchall()

    result = []
    if cold:
        result.append({
            **cold,
            "is_cold_start_account": True,
            "group": user_tier_label(cold["interaction_count"], True),
        })
    for r in tiered_rows:
        result.append({
            **r,
            "is_cold_start_account": False,
            "group": user_tier_label(r["interaction_count"], False),
        })
    return to_native(result)


@app.get("/api/users/random")
def users_random(tier: Literal["any", "high", "medium", "low"] = Query("any")):
    """从全库 41.2 万真实用户中按指定活跃度随机抽取 1 名用户。"""
    with get_cursor() as cur:
        if tier == "high":
            having_sql = "HAVING COUNT(*) >= 30"
        elif tier == "medium":
            having_sql = "HAVING COUNT(*) BETWEEN 8 AND 29"
        elif tier == "low":
            having_sql = "HAVING COUNT(*) BETWEEN 2 AND 7"
        else:
            having_sql = "HAVING COUNT(*) >= 2"

        cur.execute(
            f"""
            WITH pool AS (
                SELECT user_id, COUNT(*) AS n
                FROM interactions
                WHERE user_id <> %s
                GROUP BY user_id
                {having_sql}
                LIMIT 500
            )
            SELECT p.user_id, u.username, p.n AS interaction_count
            FROM pool p JOIN users u USING (user_id)
            ORDER BY RANDOM()
            LIMIT 1
            """,
            (config.COLD_START_USER_ID,),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "未找到符合条件的随机用户")

    return to_native({
        **row,
        "is_cold_start_account": False,
        "group": user_tier_label(row["interaction_count"], False),
    })


def _user_list_item(row: dict) -> dict:
    return {
        **row,
        "is_cold_start_account": row["user_id"] == config.COLD_START_USER_ID,
        "group": user_tier_label(row["interaction_count"], row["user_id"] == config.COLD_START_USER_ID),
    }


@app.get("/api/users/browse")
def users_browse(
    q: str = Query("", max_length=64),
    offset: int = Query(0, ge=0),
    limit: int = Query(30, ge=1, le=100),
):
    """全库用户分页浏览；带 q 时按 user_id / username 模糊检索。"""
    q = q.strip()
    with get_cursor() as cur:
        if q:
            pattern = f"%{escape_like(q)}%"
            cur.execute(
                """
                SELECT COUNT(*) AS total FROM users u
                WHERE u.user_id ILIKE %s OR u.username ILIKE %s
                """,
                (pattern, pattern),
            )
            total = cur.fetchone()["total"]
            cur.execute(
                """
                SELECT u.user_id, u.username,
                       (SELECT COUNT(*) FROM interactions i WHERE i.user_id = u.user_id) AS interaction_count
                FROM users u
                WHERE u.user_id ILIKE %s OR u.username ILIKE %s
                ORDER BY interaction_count DESC, u.user_id
                LIMIT %s OFFSET %s
                """,
                (pattern, pattern, limit, offset),
            )
        else:
            cur.execute(
                """
                SELECT COUNT(*) AS total FROM (
                    SELECT user_id FROM interactions
                    WHERE user_id <> %s
                    GROUP BY user_id
                    HAVING COUNT(*) >= 2
                ) t
                """,
                (config.COLD_START_USER_ID,),
            )
            total = cur.fetchone()["total"]
            cur.execute(
                """
                SELECT u.user_id, u.username, stats.n AS interaction_count
                FROM (
                    SELECT user_id, COUNT(*) AS n
                    FROM interactions
                    WHERE user_id <> %s
                    GROUP BY user_id
                    HAVING COUNT(*) >= 2
                ) stats
                JOIN users u ON u.user_id = stats.user_id
                ORDER BY stats.n DESC, u.user_id
                LIMIT %s OFFSET %s
                """,
                (config.COLD_START_USER_ID, limit, offset),
            )
        rows = cur.fetchall()

    items = [_user_list_item(r) for r in rows]
    return to_native({
        "q": q,
        "total": total,
        "offset": offset,
        "limit": limit,
        "count": len(items),
        "has_more": offset + len(items) < total,
        "items": items,
    })


@app.get("/api/users/search")
def users_search(
    q: str = Query("", max_length=64),
    limit: int = Query(15, ge=1, le=50),
    offset: int = Query(0, ge=0),
):
    """按 user_id 或 username 模糊检索全库任意用户（兼容旧接口；推荐用 /api/users/browse）。"""
    q = q.strip()
    if not q:
        return []
    return users_browse(q=q, offset=offset, limit=limit)["items"]


@app.get("/api/users/{user_id}/history")
def user_history(user_id: str, limit: int = Query(30, ge=1, le=100)):
    _ensure_behaviors()
    with get_cursor() as cur:
        if not user_exists(cur, user_id):
            raise HTTPException(404, "用户不存在")
        cur.execute(
            f"""
            WITH merged AS (
                SELECT item_id, rating::float8 AS user_rating, action_type AS user_action,
                       is_fav, timestamp AS ts
                FROM interactions
                WHERE user_id = %s
                UNION ALL
                SELECT item_id, NULL::float8 AS user_rating,
                       CASE WHEN behavior_type = 'buy' THEN 'purchase' ELSE behavior_type END AS user_action,
                       (behavior_type = 'fav') AS is_fav,
                       created_at AS ts
                FROM user_behaviors
                WHERE user_id = %s AND behavior_type <> 'dislike'
            ),
            dedup AS (
                SELECT DISTINCT ON (item_id)
                       item_id,
                       MAX(user_rating) OVER (PARTITION BY item_id) AS user_rating,
                       user_action,
                       BOOL_OR(is_fav) OVER (PARTITION BY item_id) AS is_fav,
                       ts
                FROM merged
                ORDER BY item_id, ts DESC
            )
            SELECT {LIST_COLUMNS}, d.user_rating, d.user_action, d.is_fav, d.ts AS timestamp
            FROM dedup d JOIN products p ON p.item_id = d.item_id
            ORDER BY d.ts DESC LIMIT %s
            """,
            (user_id, user_id, limit),
        )
        rows = cur.fetchall()
        cur.execute(
            """
            SELECT COUNT(DISTINCT item_id) AS n FROM (
                SELECT item_id FROM interactions WHERE user_id = %s
                UNION ALL
                SELECT item_id FROM user_behaviors WHERE user_id = %s AND behavior_type <> 'dislike'
            ) t
            """,
            (user_id, user_id),
        )
        total = cur.fetchone()["n"]
    return to_native({"user_id": user_id, "total": total, "items": rows})


@app.get("/api/users/{user_id}/behavior-summary")
def user_behavior_summary(user_id: str, days: int = Query(30, ge=1, le=365)):
    """返回用户近 N 天隐式行为漏斗分布、有效浏览率、实时捕捉到的兴趣品类/品牌及近期明细。"""
    _ensure_behaviors()
    since_ms = now_ms() - days * 86_400_000
    with get_cursor() as cur:
        if not user_exists(cur, user_id):
            raise HTTPException(404, "用户不存在")
        cur.execute(
            """
            SELECT behavior_type,
                   COUNT(*) AS total_cnt,
                   COUNT(*) FILTER (WHERE behavior_type = 'pv' AND dwell_ms >= 3000) AS eff_pv_cnt,
                   AVG(dwell_ms) FILTER (WHERE behavior_type = 'pv' AND dwell_ms > 0)::float8 AS avg_dwell_ms
            FROM user_behaviors
            WHERE user_id = %s AND created_at >= %s
            GROUP BY behavior_type
            """,
            (user_id, since_ms),
        )
        funnel = {"pv": 0, "effective_pv": 0, "fav": 0, "cart": 0, "buy": 0, "dislike": 0}
        avg_dwell_ms = 0.0
        for r in cur.fetchall():
            bt = r["behavior_type"]
            if bt in funnel:
                funnel[bt] = int(r["total_cnt"] or 0)
            if bt == "pv":
                funnel["effective_pv"] = int(r["eff_pv_cnt"] or 0)
                avg_dwell_ms = round(float(r["avg_dwell_ms"] or 0.0), 1)

        cur.execute(
            """
            SELECT COALESCE(p.sub_category, '其他') AS name, COUNT(*) AS count
            FROM user_behaviors b JOIN products p ON p.item_id = b.item_id
            WHERE b.user_id = %s AND b.created_at >= %s AND b.behavior_type <> 'dislike'
            GROUP BY 1 ORDER BY 2 DESC LIMIT 5
            """,
            (user_id, since_ms),
        )
        top_categories = cur.fetchall()

        cur.execute(
            """
            SELECT p.brand AS name, COUNT(*) AS count
            FROM user_behaviors b JOIN products p ON p.item_id = b.item_id
            WHERE b.user_id = %s AND b.created_at >= %s
              AND b.behavior_type <> 'dislike' AND p.brand IS NOT NULL AND p.brand <> ''
            GROUP BY 1 ORDER BY 2 DESC LIMIT 5
            """,
            (user_id, since_ms),
        )
        top_brands = cur.fetchall()

        cur.execute(
            """
            SELECT b.id, b.item_id, b.behavior_type, b.dwell_ms, b.created_at,
                   COALESCE(p.title_zh, p.title) AS title_zh, p.sub_category, p.brand
            FROM user_behaviors b JOIN products p ON p.item_id = b.item_id
            WHERE b.user_id = %s
            ORDER BY b.created_at DESC LIMIT 15
            """,
            (user_id,),
        )
        recent = cur.fetchall()

        cur.execute("SELECT COUNT(*) AS cnt FROM interactions WHERE user_id = %s AND rating IS NOT NULL", (user_id,))
        explicit_cnt = cur.fetchone()["cnt"]

    eff_ratio = round(funnel["effective_pv"] / funnel["pv"], 4) if funnel["pv"] > 0 else 0.0
    return to_native({
        "user_id": user_id,
        "days": days,
        "funnel": funnel,
        "effective_pv_ratio": eff_ratio,
        "avg_pv_dwell_ms": avg_dwell_ms,
        "explicit_rating_count": explicit_cnt,
        "top_categories": top_categories,
        "top_brands": top_brands,
        "recent": recent,
        "default_weights": DEFAULT_BEHAVIOR_WEIGHTS,
    })


@app.delete("/api/users/{user_id}/interactions")
def reset_user(user_id: str, auth_uid: Optional[str] = Depends(get_optional_user_id)):
    _ensure_auth()
    _ensure_behaviors()
    with get_cursor(commit=True) as cur:
        is_resettable_demo = user_id in RESETTABLE_USERS
        is_own_account = auth_uid == user_id and get_account(cur, user_id) is not None
        if not (is_resettable_demo or is_own_account):
            raise HTTPException(403, "仅允许重置冷启动测试账号或您本人的注册账号")
        cur.execute("DELETE FROM interactions WHERE user_id = %s", (user_id,))
        deleted_inter = cur.rowcount
        cur.execute("DELETE FROM user_behaviors WHERE user_id = %s", (user_id,))
        deleted_beh = cur.rowcount
        cur.execute("DELETE FROM user_cart WHERE user_id = %s", (user_id,))
    return {
        "success": True,
        "user_id": user_id,
        "deleted": deleted_inter,
        "deleted_behaviors": deleted_beh,
        "interaction_count": 0,
    }


# ----------------------------------------------------------------------------
# 美妆中英文同义词检索扩展与游标编解码
# ----------------------------------------------------------------------------
BEAUTY_SYNONYM_GROUPS: list[list[str]] = [
    ["防晒", "防晒霜", "隔离", "sunscreen", "spf", "sunblock"],
    ["口红", "唇膏", "唇釉", "唇彩", "lipstick", "lip gloss", "lip tint"],
    ["润唇膏", "润唇", "护唇", "lip balm", "chapstick"],
    ["面霜", "保湿霜", "润肤霜", "cream", "moisturizer"],
    ["乳液", "润肤露", "lotion", "emulsion"],
    ["身体乳", "body lotion", "body butter", "body cream"],
    ["精华", "精华液", "肌底液", "serum", "essence", "ampoule"],
    ["洁面", "洗面奶", "洁面乳", "cleanser", "face wash", "facial wash"],
    ["卸妆", "卸妆水", "卸妆油", "makeup remover", "cleansing oil", "micellar"],
    ["洗发水", "洗发露", "洗发", "shampoo"],
    ["护发素", "发膜", "conditioner", "hair mask"],
    ["香水", "香氛", "古龙", "perfume", "fragrance", "cologne", "eau de"],
    ["粉底", "粉底液", "气垫", "foundation", "bb cream", "cc cream", "cushion"],
    ["遮瑕", "遮瑕膏", "concealer"],
    ["腮红", "胭脂", "blush"],
    ["眼影", "eyeshadow", "eye shadow"],
    ["眼线", "眼线笔", "眼线液", "eyeliner"],
    ["睫毛膏", "假睫毛", "睫毛", "mascara", "eyelash", "lashes"],
    ["眉笔", "眉粉", "染眉", "eyebrow", "brow"],
    ["散粉", "蜜粉", "定妆", "setting powder", "setting spray", "primer"],
    ["面膜", "face mask", "sheet mask", "facial mask"],
    ["爽肤水", "化妆水", "柔肤水", "toner", "facial mist"],
    ["眼霜", "eye cream", "eye serum"],
    ["沐浴露", "沐浴乳", "香皂", "body wash", "shower gel", "soap"],
    ["指甲油", "美甲", "护甲", "nail polish", "gel polish", "manicure", "cuticle"],
    ["牙膏", "牙刷", "漱口水", "口腔", "toothpaste", "toothbrush", "mouthwash", "whitening"],
    ["剃须", "刮胡", "脱毛", "razor", "shaver", "shaving", "waxing", "epilator"],
    ["假发", "发饰", "发夹", "wig", "hair clip", "headband", "scrunchie"],
    ["化妆刷", "美妆蛋", "makeup brush", "beauty blender", "sponge"],
    ["护手霜", "hand cream", "hand lotion"],
    ["玻尿酸", "透明质酸", "hyaluronic"],
    ["烟酰胺", "niacinamide"],
    ["视黄醇", "a醇", "retinol"],
    ["维c", "维生素c", "vitamin c"],
    ["精油", "essential oil"],
]


def _expand_query_terms(q: str) -> tuple[list[list[str]], list[str]]:
    """
    将用户搜索词扩展为按词组 AND、组内同义词 OR 的检索条件。
    返回: (term_groups, synonyms_used)
    """
    q_clean = q.strip()
    if not q_clean:
        return [], []
    q_low = q_clean.lower()

    # 1. 先检查整句是否命中某同义词组
    matched_whole: list[str] = []
    for grp in BEAUTY_SYNONYM_GROUPS:
        if any(term == q_low or (len(term) >= 2 and term in q_low and len(q_low) <= len(term) + 2) for term in grp):
            matched_whole = grp
            break
    if matched_whole:
        terms = [q_clean] + [t for t in matched_whole if t.lower() != q_low]
        syns = [t for t in matched_whole if t.lower() != q_low]
        return [terms[:6]], syns[:6]

    # 2. 按空格拆分为多个关键词，分别尝试同义词扩展
    tokens = [tok for tok in q_clean.split() if tok]
    groups: list[list[str]] = []
    syns_used: list[str] = []
    for tok in tokens[:4]:
        tok_low = tok.lower()
        expanded = [tok]
        for grp in BEAUTY_SYNONYM_GROUPS:
            if any(t == tok_low for t in grp):
                for t in grp:
                    if t.lower() != tok_low and t not in expanded:
                        expanded.append(t)
                        if t not in syns_used:
                            syns_used.append(t)
                break
        groups.append(expanded[:6])
    return groups, syns_used[:8]


def _encode_cursor(payload: dict) -> str:
    raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _decode_cursor(cursor: Optional[str], expected_sort: str, expected_q: str) -> Optional[list]:
    if not cursor:
        return None
    try:
        padding = "=" * (-len(cursor) % 4)
        raw = base64.urlsafe_b64decode(cursor + padding).decode("utf-8")
        data = json.loads(raw)
        if data.get("sort") != expected_sort or data.get("q", "") != expected_q:
            return None
        vals = data.get("v")
        return vals if isinstance(vals, list) else None
    except Exception:
        return None


# ----------------------------------------------------------------------------
# 分类与商品（固定路径必须写在 /api/products/{item_id} 之前）
# ----------------------------------------------------------------------------
@app.get("/api/categories")
def categories(response: Response, refresh: bool = False):
    def _build():
        with get_cursor() as cur:
            cur.execute(
                "SELECT sub_category AS name, COUNT(*) AS count FROM products "
                "WHERE sub_category IS NOT NULL AND sub_category <> '' "
                "GROUP BY sub_category ORDER BY count DESC LIMIT 15"
            )
            return to_native(cur.fetchall())

    return _get_cached_or_build("categories", refresh, response, _build)


@app.get("/api/products/suggest")
def products_suggest(
    q: str = Query("", max_length=100),
    limit: int = Query(8, ge=1, le=20),
):
    q = q.strip()
    with get_cursor() as cur:
        if not q:
            cur.execute(
                "SELECT brand AS name, COUNT(*) AS count FROM products "
                "WHERE brand IS NOT NULL AND brand <> '' "
                "GROUP BY brand ORDER BY count DESC LIMIT 5"
            )
            brands = cur.fetchall()
            cur.execute(
                "SELECT sub_category AS name, COUNT(*) AS count FROM products "
                "WHERE sub_category IS NOT NULL AND sub_category <> '' "
                "GROUP BY sub_category ORDER BY count DESC LIMIT 5"
            )
            cats = cur.fetchall()
            cur.execute(
                "SELECT t AS name, COUNT(*) AS count FROM products, UNNEST(tags) AS t "
                "GROUP BY t ORDER BY count DESC LIMIT 5"
            )
            tags = cur.fetchall()
            return to_native({"query": q, "products": [], "brands": brands, "categories": cats, "tags": tags})

        pattern = f"%{escape_like(q)}%"
        prefix = f"{escape_like(q)}%"
        cur.execute(
            "SELECT p.item_id, p.title, COALESCE(p.title_zh, p.title) AS title_zh, "
            "p.price::float8 AS price, p.avg_rating::float8 AS avg_rating, "
            "p.sub_category, COALESCE(p.brand, '') AS brand, p.image_url "
            "FROM products p "
            "WHERE p.title ILIKE %s OR p.title_zh ILIKE %s OR p.brand ILIKE %s "
            "ORDER BY ((p.title ILIKE %s) OR (p.title_zh ILIKE %s)) DESC, p.hot_score DESC LIMIT %s",
            (pattern, pattern, pattern, prefix, prefix, limit),
        )
        products = cur.fetchall()

        cur.execute(
            "SELECT brand AS name, COUNT(*) AS count FROM products "
            "WHERE brand IS NOT NULL AND brand <> '' AND brand ILIKE %s "
            "GROUP BY brand ORDER BY count DESC LIMIT 5",
            (pattern,),
        )
        brands = cur.fetchall()

        cur.execute(
            "SELECT sub_category AS name, COUNT(*) AS count FROM products "
            "WHERE sub_category IS NOT NULL AND sub_category <> '' AND sub_category ILIKE %s "
            "GROUP BY sub_category ORDER BY count DESC LIMIT 5",
            (pattern,),
        )
        cats = cur.fetchall()

        cur.execute(
            "SELECT t AS name, COUNT(*) AS count FROM products, UNNEST(tags) AS t "
            "WHERE t ILIKE %s GROUP BY t ORDER BY count DESC LIMIT 5",
            (pattern,),
        )
        tags = cur.fetchall()

    return to_native({
        "query": q,
        "products": products,
        "brands": brands,
        "categories": cats,
        "tags": tags,
    })


@app.get("/api/products/facets")
def products_facets(response: Response, refresh: bool = False):
    def _build():
        with get_cursor() as cur:
            cur.execute(
                "SELECT brand AS name, COUNT(*) AS count FROM products "
                "WHERE brand IS NOT NULL AND brand <> '' "
                "GROUP BY brand ORDER BY count DESC LIMIT 30"
            )
            brands = cur.fetchall()
            cur.execute(
                "SELECT t AS name, COUNT(*) AS count FROM products, UNNEST(tags) AS t "
                "GROUP BY t ORDER BY count DESC LIMIT 25"
            )
            tags = cur.fetchall()
            return to_native({"brands": brands, "tags": tags})

    return _get_cached_or_build("products_facets", refresh, response, _build)


@app.get("/api/products/batch")
def products_batch(ids: str = Query("", max_length=512)):
    raw_ids = [s.strip() for s in ids.split(",") if s.strip()]
    deduped: list[str] = list(dict.fromkeys(raw_ids))
    if len(deduped) > 8:
        raise HTTPException(422, "一次最多批量查询 8 件商品")
    if not deduped:
        return {"items": []}
    with get_cursor() as cur:
        cur.execute(f"SELECT {LIST_COLUMNS} FROM products p WHERE p.item_id = ANY(%s)", (deduped,))
        by_id = {r["item_id"]: r for r in cur.fetchall()}
    ordered = [by_id[iid] for iid in deduped if iid in by_id]
    return to_native({"items": ordered})


@app.get("/api/products/hot")
def products_hot(limit: int = Query(12, ge=1, le=100)):
    with get_cursor() as cur:
        return to_native(fetch_hot(cur, limit))


def _fetch_cat_top(cur, sub_category: str, limit: int) -> list:
    """读取指定美妆子分类的热门商品（按规范化英文标题去重）。"""
    cur.execute(
        f"SELECT {LIST_COLUMNS} FROM products p "
        "WHERE p.sub_category = %s ORDER BY p.hot_score DESC LIMIT %s",
        (sub_category, limit * 3),
    )
    items = []
    seen_titles: set[str] = set()
    for row in cur.fetchall():
        norm = " ".join(str(row["title"]).lower().split())
        if norm in seen_titles:
            continue
        seen_titles.add(norm)
        items.append(row)
        if len(items) >= limit:
            break
    return items


@app.get("/api/home/beauty-showcase")
def home_beauty_showcase(response: Response, refresh: bool = False):
    """返回首页 Amazon 风格美妆橱窗聚合数据（6 个核心 quad_cards + 4 个 dept_cards + 2 个横向货架）。"""
    def _build():
        quad_cats = ["护肤", "彩妆", "美发护发", "香水香氛", "美甲", "身体沐浴"]
        dept_cats = ["口腔护理", "剃须脱毛", "假发发饰", "美容工具及其他"]
        with get_cursor() as cur:
            quad_cards = [{"category": cat, "items": _fetch_cat_top(cur, cat, 4)} for cat in quad_cats]
            dept_cards = [{"category": cat, "items": _fetch_cat_top(cur, cat, 4)} for cat in dept_cats]
            shelves = [
                {"title": "护肤人气热卖", "category": "护肤", "items": _fetch_cat_top(cur, "护肤", 12)},
                {"title": "彩妆口碑榜单", "category": "彩妆", "items": _fetch_cat_top(cur, "彩妆", 12)},
            ]
        return to_native({
            "quad_cards": quad_cards,
            "dept_cards": dept_cards,
            "shelves": shelves,
        })

    return _get_cached_or_build("home_beauty_showcase", refresh, response, _build)


@app.get("/api/products/search")
def products_search(
    q: str = Query("", max_length=100),
    category: str = Query("", max_length=64),
    brand: str = Query("", max_length=64),
    tag: str = Query("", max_length=64),
    has_price: Optional[bool] = Query(None),
    min_rating: Optional[float] = Query(None, ge=0, le=5),
    min_price: Optional[float] = Query(None, ge=0),
    max_price: Optional[float] = Query(None, ge=0),
    sort: Literal["default", "hot", "rating", "reviews", "price_asc", "price_desc"] = Query("default"),
    offset: int = Query(0, ge=0, le=120000),
    limit: int = Query(24, ge=1, le=100),
    cursor: Optional[str] = Query(None, max_length=256),
    skip_count: bool = Query(False),
):
    q = q.strip()
    category = category.strip()
    brand = brand.strip()
    tag = tag.strip()

    conds: list[str] = []
    params: list = []
    synonyms_used: list[str] = []
    raw_pattern = f"%{escape_like(q)}%" if q else ""

    if q:
        term_groups, synonyms_used = _expand_query_terms(q)
        for grp in term_groups:
            or_clauses = []
            for term in grp:
                pat = f"%{escape_like(term)}%"
                or_clauses.append("(p.title ILIKE %s OR p.title_zh ILIKE %s OR p.brand ILIKE %s)")
                params += [pat, pat, pat]
            conds.append("(" + " OR ".join(or_clauses) + ")")
    if category:
        conds.append("p.sub_category = %s")
        params.append(category)
    if brand:
        conds.append("p.brand = %s")
        params.append(brand)
    if tag:
        tag_list = [t.strip() for t in tag.split(",") if t.strip()]
        if tag_list:
            conds.append("p.tags @> %s::text[]")
            params.append(tag_list)
    if has_price is True:
        conds.append("p.price IS NOT NULL AND p.price > 0")
    elif has_price is False:
        conds.append("(p.price IS NULL OR p.price <= 0)")
    if min_rating is not None:
        conds.append("p.avg_rating >= %s")
        params.append(min_rating)
    if min_price is not None:
        conds.append("p.price >= %s")
        params.append(min_price)
    if max_price is not None:
        conds.append("p.price <= %s")
        params.append(max_price)

    base_where = ("WHERE " + " AND ".join(conds)) if conds else ""

    # 排序与游标关键字段定义
    has_q_default = bool(q and sort == "default")
    extra_select = ""
    extra_select_params: list = []

    if has_q_default:
        hit_expr = "((p.title ILIKE %s) OR (p.title_zh ILIKE %s))::int"
        extra_select = f", {hit_expr} AS _title_hit"
        extra_select_params = [raw_pattern, raw_pattern]
        order_sql = (
            f"ORDER BY {hit_expr} DESC, COALESCE(p.hot_score, 0)::float8 DESC, p.item_id ASC"
        )
        order_params = [raw_pattern, raw_pattern]
        key_expr = f"(-({hit_expr}), -COALESCE(p.hot_score, 0)::float8, p.item_id)"
    elif sort == "rating":
        order_sql = (
            "ORDER BY COALESCE(p.avg_rating, 0)::float8 DESC, "
            "COALESCE(p.rating_num, 0) DESC, COALESCE(p.hot_score, 0)::float8 DESC, p.item_id ASC"
        )
        order_params = []
        key_expr = "(-COALESCE(p.avg_rating, 0)::float8, -COALESCE(p.rating_num, 0), -COALESCE(p.hot_score, 0)::float8, p.item_id)"
    elif sort == "reviews":
        order_sql = (
            "ORDER BY COALESCE(p.rating_num, 0) DESC, "
            "COALESCE(p.hot_score, 0)::float8 DESC, p.item_id ASC"
        )
        order_params = []
        key_expr = "(-COALESCE(p.rating_num, 0), -COALESCE(p.hot_score, 0)::float8, p.item_id)"
    elif sort == "price_asc":
        order_sql = (
            "ORDER BY (p.price IS NULL)::int ASC, COALESCE(p.price, 0)::float8 ASC, "
            "COALESCE(p.hot_score, 0)::float8 DESC, p.item_id ASC"
        )
        order_params = []
        key_expr = "((p.price IS NULL)::int, COALESCE(p.price, 0)::float8, -COALESCE(p.hot_score, 0)::float8, p.item_id)"
    elif sort == "price_desc":
        order_sql = (
            "ORDER BY (p.price IS NULL)::int ASC, COALESCE(p.price, 0)::float8 DESC, "
            "COALESCE(p.hot_score, 0)::float8 DESC, p.item_id ASC"
        )
        order_params = []
        key_expr = "((p.price IS NULL)::int, -COALESCE(p.price, 0)::float8, -COALESCE(p.hot_score, 0)::float8, p.item_id)"
    else:
        order_sql = "ORDER BY COALESCE(p.hot_score, 0)::float8 DESC, p.item_id ASC"
        order_params = []
        key_expr = "(-COALESCE(p.hot_score, 0)::float8, p.item_id)"

    cursor_vals = _decode_cursor(cursor, sort, q)
    query_conds = list(conds)
    query_params_where = list(params)
    if cursor_vals is not None:
        placeholders = ", ".join(["%s"] * len(cursor_vals))
        query_conds.append(f"{key_expr} > ({placeholders})")
        if has_q_default:
            query_params_where += [raw_pattern, raw_pattern]
        query_params_where += cursor_vals

    full_where = ("WHERE " + " AND ".join(query_conds)) if query_conds else ""
    effective_offset = 0 if cursor_vals is not None else offset
    query_params = extra_select_params + query_params_where + order_params + [limit + 1, effective_offset]

    with get_cursor() as cur:
        total: Optional[int] = None
        if not skip_count and cursor_vals is None:
            cur.execute(f"SELECT COUNT(*) AS total FROM products p {base_where}", params)
            total = cur.fetchone()["total"]
        cur.execute(
            f"SELECT {LIST_COLUMNS}{extra_select} FROM products p {full_where} {order_sql} LIMIT %s OFFSET %s",
            query_params,
        )
        rows = cur.fetchall()

    has_more_rows = len(rows) > limit
    items = rows[:limit]
    next_cursor: Optional[str] = None
    if has_more_rows and items:
        last = items[-1]
        if has_q_default:
            v = [-int(last.get("_title_hit") or 0), -float(last.get("hot_score") or 0.0), last["item_id"]]
        elif sort == "rating":
            v = [
                -float(last.get("avg_rating") or 0.0),
                -int(last.get("rating_num") or 0),
                -float(last.get("hot_score") or 0.0),
                last["item_id"],
            ]
        elif sort == "reviews":
            v = [-int(last.get("rating_num") or 0), -float(last.get("hot_score") or 0.0), last["item_id"]]
        elif sort == "price_asc":
            p_null = 1 if last.get("price") is None else 0
            v = [p_null, float(last.get("price") or 0.0), -float(last.get("hot_score") or 0.0), last["item_id"]]
        elif sort == "price_desc":
            p_null = 1 if last.get("price") is None else 0
            v = [p_null, -float(last.get("price") or 0.0), -float(last.get("hot_score") or 0.0), last["item_id"]]
        else:
            v = [-float(last.get("hot_score") or 0.0), last["item_id"]]
        next_cursor = _encode_cursor({"sort": sort, "q": q, "v": v})

    for it in items:
        it.pop("_title_hit", None)

    has_more = has_more_rows if total is None else ((effective_offset + len(items)) < total)
    return to_native({
        "q": q,
        "category": category,
        "brand": brand,
        "tag": tag,
        "has_price": has_price,
        "min_rating": min_rating,
        "min_price": min_price,
        "max_price": max_price,
        "sort": sort,
        "offset": effective_offset,
        "limit": limit,
        "total": total,
        "count": len(items),
        "has_more": has_more,
        "next_cursor": next_cursor,
        "synonyms_used": synonyms_used,
        "items": items,
    })


@app.get("/api/products/{item_id}")
def product_detail(item_id: str, user_id: Optional[str] = None):
    with get_cursor() as cur:
        cur.execute(
            f"SELECT {LIST_COLUMNS}, p.description FROM products p WHERE p.item_id = %s",
            (item_id,),
        )
        product = cur.fetchone()
        if not product:
            raise HTTPException(404, "商品不存在")
        product = dict(product, user_rating=None, user_action=None, user_is_fav=False)
        if user_id:
            cur.execute(
                "SELECT rating::float8 AS rating, action_type, is_fav FROM interactions "
                "WHERE user_id = %s AND item_id = %s",
                (user_id, item_id),
            )
            row = cur.fetchone()
            if row:
                product.update(user_rating=row["rating"], user_action=row["action_type"],
                               user_is_fav=row["is_fav"])
    return to_native(product)


@app.get("/api/products/{item_id}/rating-stats")
def product_rating_stats(item_id: str):
    with get_cursor() as cur:
        cur.execute(
            "SELECT item_id, avg_rating::float8 AS avg_rating, rating_num FROM products WHERE item_id = %s",
            (item_id,),
        )
        prod = cur.fetchone()
        if not prod:
            raise HTTPException(404, "商品不存在")

        cur.execute(
            "SELECT LEAST(GREATEST(ROUND(rating)::int, 1), 5) AS star, COUNT(*) AS cnt "
            "FROM interactions WHERE item_id = %s AND rating IS NOT NULL GROUP BY 1",
            (item_id,),
        )
        hist_rows = cur.fetchall()
        histogram = {"5": 0, "4": 0, "3": 0, "2": 0, "1": 0}
        total_ratings = 0
        weighted_sum = 0.0
        for r in hist_rows:
            s_key = str(r["star"])
            cnt = int(r["cnt"])
            histogram[s_key] = cnt
            total_ratings += cnt
            weighted_sum += int(r["star"]) * cnt

        cur.execute(
            "SELECT AVG(rating)::float8 AS avg_r FROM interactions WHERE item_id = %s AND rating IS NOT NULL",
            (item_id,),
        )
        avg_row = cur.fetchone()
        avg_rating = (
            round(float(avg_row["avg_r"]), 2)
            if avg_row and avg_row["avg_r"] is not None
            else float(prod["avg_rating"] or 0.0)
        )

        cur.execute(
            "SELECT TO_CHAR(to_timestamp("
            "  CASE WHEN timestamp >= 1000000000000 THEN timestamp / 1000.0 ELSE timestamp END"
            "), 'YYYY-MM') AS month, "
            "COUNT(*) AS count, ROUND(AVG(rating)::numeric, 2)::float8 AS avg "
            "FROM interactions WHERE item_id = %s AND rating IS NOT NULL GROUP BY 1 ORDER BY 1 DESC LIMIT 12",
            (item_id,),
        )
        trend = list(reversed(cur.fetchall()))

    return to_native({
        "item_id": item_id,
        "total_ratings": total_ratings,
        "avg_rating": avg_rating,
        "histogram": histogram,
        "monthly_trend": trend,
    })


# ----------------------------------------------------------------------------
# 推荐
# ----------------------------------------------------------------------------
@app.get("/api/recommend/similar/{item_id}")
def recommend_similar(item_id: str, limit: int = Query(6, ge=1, le=20)):
    with get_cursor() as cur:
        cur.execute("SELECT sub_category FROM products WHERE item_id = %s", (item_id,))
        base = cur.fetchone()
        if not base:
            raise HTTPException(404, "商品不存在")

        cur.execute("SELECT similar_items FROM item_similarity WHERE item_id = %s", (item_id,))
        row = cur.fetchone()
        sims = (row["similar_items"] if row else None) or []

        # 多取一些候选，防止个别商品已下架导致 JOIN 后不足
        cand = [s for s in sims if s.get("item_id") != item_id][: limit * 2]
        prods = fetch_products_by_ids(cur, [s["item_id"] for s in cand])
        items = []
        for s in cand:
            p = prods.get(s["item_id"])
            if p:
                items.append({**p, "score": float(s["score"]), "is_fallback": False})
            if len(items) >= limit:
                break

        # 保底：同子分类热门 -> 全站热门
        if len(items) < limit:
            exclude = [item_id] + [it["item_id"] for it in items]
            cur.execute(
                f"SELECT {LIST_COLUMNS} FROM products p "
                "WHERE p.sub_category = %s AND NOT (p.item_id = ANY(%s)) "
                "ORDER BY p.hot_score DESC LIMIT %s",
                (base["sub_category"], exclude, limit - len(items)),
            )
            for p in cur.fetchall():
                items.append({**p, "score": None, "is_fallback": True})
        if len(items) < limit:
            exclude = {item_id} | {it["item_id"] for it in items}
            for p in fetch_hot(cur, limit - len(items), exclude):
                items.append({**p, "score": None, "is_fallback": True})

    return to_native({"item_id": item_id, "items": items})


@app.get("/api/recommend/user/{user_id}")
def recommend_user(
    user_id: str,
    limit: int = Query(12, ge=1, le=50),
    w_pv: Optional[float] = Query(None, ge=0.0, le=10.0),
    w_fav: Optional[float] = Query(None, ge=0.0, le=10.0),
    w_cart: Optional[float] = Query(None, ge=0.0, le=10.0),
    w_buy: Optional[float] = Query(None, ge=0.0, le=10.0),
):
    _ensure_auth()
    _ensure_behaviors()
    b_overrides = {
        k: v for k, v in (("pv", w_pv), ("fav", w_fav), ("cart", w_cart), ("buy", w_buy)) if v is not None
    }
    with get_cursor() as cur:
        if not user_exists(cur, user_id):
            raise HTTPException(404, "用户不存在")
        acc = get_account(cur, user_id)
        prefs = list((acc or {}).get("preferred_categories") or [])
        result = recommend_for_user(
            cur,
            user_id,
            limit=limit,
            prefs=prefs,
            behavior_weights=b_overrides or None,
        )
    return to_native(result)


# ----------------------------------------------------------------------------
# 数据全景看板
# ----------------------------------------------------------------------------
DASHBOARD_TTL = 600  # 秒；全表聚合较重，结果在进程内缓存
_dashboard_cache: dict = {"at": 0.0, "data": None}
_dashboard_lock = threading.Lock()

ACTIVITY_BUCKETS = [
    ("none", "无行为", None, 0),
    ("one", "仅 1 条", 1, 1),
    ("low", "长尾 2~7 条", 2, 7),
    ("medium", "中活跃 8~29 条", 8, 29),
    ("high", "高活跃 ≥30 条", 30, None),
]


def _build_dashboard(cur) -> dict:
    cur.execute(
        """
        SELECT (SELECT COUNT(*) FROM products)        AS products,
               (SELECT COUNT(*) FROM users)           AS users,
               (SELECT COUNT(*) FROM interactions)    AS interactions,
               (SELECT COUNT(*) FROM item_similarity) AS item_similarity
        """
    )
    tables = cur.fetchone()

    cur.execute(
        """
        SELECT COUNT(*) FILTER (WHERE price IS NOT NULL)   AS with_price,
               COUNT(*) FILTER (WHERE rating_num > 0)      AS with_rating,
               COUNT(*) FILTER (WHERE brand IS NOT NULL AND brand <> '') AS with_brand,
               COUNT(*) FILTER (WHERE tags IS NOT NULL AND cardinality(tags) > 0) AS with_tags,
               AVG(avg_rating) FILTER (WHERE rating_num > 0)::float8 AS mean_rating,
               percentile_cont(0.8) WITHIN GROUP (ORDER BY rating_num)::float8 AS m_quantile,
               MAX(rating_num) AS max_rating_num
        FROM products
        """
    )
    product_stats = cur.fetchone()

    cur.execute(
        """
        SELECT COALESCE(sub_category, '未分类') AS name, COUNT(*) AS count,
               AVG(avg_rating) FILTER (WHERE rating_num > 0)::float8 AS avg_rating,
               AVG(price) FILTER (WHERE price IS NOT NULL AND price > 0)::float8 AS avg_price,
               SUM(rating_num) AS reviews,
               AVG(hot_score)::float8 AS avg_hot
        FROM products GROUP BY 1 ORDER BY 2 DESC
        """
    )
    categories = cur.fetchall()

    cur.execute(
        """
        WITH c AS (SELECT user_id, COUNT(*) AS n FROM interactions GROUP BY user_id)
        SELECT COUNT(*) AS active_users,
               COUNT(*) FILTER (WHERE n = 1)                AS one,
               COUNT(*) FILTER (WHERE n BETWEEN 2 AND 7)    AS low,
               COUNT(*) FILTER (WHERE n BETWEEN 8 AND 29)   AS medium,
               COUNT(*) FILTER (WHERE n >= 30)              AS high,
               MAX(n) AS max_n,
               percentile_cont(0.5) WITHIN GROUP (ORDER BY n)::float8 AS median_n
        FROM c
        """
    )
    act = cur.fetchone()
    act_counts = {**act, "none": tables["users"] - act["active_users"]}
    activity = [
        {"key": key, "label": label, "min": lo, "max": hi, "count": act_counts[key]}
        for key, label, lo, hi in ACTIVITY_BUCKETS
    ]

    cur.execute(
        """
        SELECT LEAST(GREATEST(ROUND(rating)::int, 1), 5) AS star, COUNT(*) AS count
        FROM interactions WHERE rating IS NOT NULL GROUP BY 1 ORDER BY 1
        """
    )
    ratings = cur.fetchall()
    cur.execute(
        """
        SELECT COUNT(*) FILTER (WHERE rating IS NOT NULL AND rating >= %s) AS positive,
               COUNT(*) FILTER (WHERE is_fav)        AS favorites,
               MIN(timestamp) AS first_ts, MAX(timestamp) AS last_ts
        FROM interactions
        """,
        (POSITIVE_THRESHOLD,),
    )
    inter_stats = cur.fetchone()

    cur.execute(
        """
        SELECT EXTRACT(YEAR FROM to_timestamp(timestamp / 1000.0))::int AS year, COUNT(*) AS count
        FROM interactions GROUP BY 1 ORDER BY 1
        """
    )
    timeline = cur.fetchall()

    # 邻居质量在约 2% 的确定性抽样上估计，避免对 200 万条邻居全量展开
    cur.execute(
        """
        WITH s AS (
            SELECT item_id, similar_items FROM item_similarity TABLESAMPLE SYSTEM (2) REPEATABLE (42)
        ), e AS (
            SELECT s.item_id, (x->>'score')::float8 AS score, x->>'item_id' AS nid
            FROM s CROSS JOIN LATERAL jsonb_array_elements(s.similar_items) AS x
        )
        SELECT COUNT(DISTINCT e.item_id) AS sampled_items,
               COUNT(*) AS sampled_pairs,
               AVG(e.score) AS avg_score,
               AVG((p1.sub_category = p2.sub_category)::int)::float8 AS same_category_ratio,
               COUNT(*) FILTER (WHERE e.score < 0.2) AS b0,
               COUNT(*) FILTER (WHERE e.score >= 0.2 AND e.score < 0.4) AS b1,
               COUNT(*) FILTER (WHERE e.score >= 0.4 AND e.score < 0.6) AS b2,
               COUNT(*) FILTER (WHERE e.score >= 0.6 AND e.score < 0.8) AS b3,
               COUNT(*) FILTER (WHERE e.score >= 0.8) AS b4
        FROM e
        JOIN products p1 ON p1.item_id = e.item_id
        JOIN products p2 ON p2.item_id = e.nid
        """
    )
    sim = cur.fetchone()
    sampled_items = sim["sampled_items"] or 0
    score_buckets = [
        {"label": label, "count": sim[k] or 0}
        for k, label in (("b0", "0~0.2"), ("b1", "0.2~0.4"), ("b2", "0.4~0.6"), ("b3", "0.6~0.8"), ("b4", "≥0.8"))
    ]

    hot_top = fetch_hot(cur, 5)
    cur.execute(
        """
        SELECT COUNT(*) AS registered,
               COUNT(*) FILTER (WHERE created_at >= CURRENT_DATE) AS today
        FROM user_accounts
        """
    )
    acc_stats = cur.fetchone()
    cur.execute("SELECT COUNT(*) AS cnt FROM orders")
    orders_count = cur.fetchone()["cnt"]

    beh_funnel = {"pv": 0, "effective_pv": 0, "fav": 0, "cart": 0, "buy": 0, "dislike": 0}
    beh_users = 0
    beh_total = 0
    try:
        cur.execute(
            """
            SELECT behavior_type,
                   COUNT(*) AS cnt,
                   COUNT(*) FILTER (WHERE behavior_type = 'pv' AND dwell_ms >= 3000) AS eff_pv
            FROM user_behaviors GROUP BY behavior_type
            """
        )
        for r in cur.fetchall():
            bt = r["behavior_type"]
            c = int(r["cnt"] or 0)
            beh_total += c
            if bt in beh_funnel:
                beh_funnel[bt] = c
            if bt == "pv":
                beh_funnel["effective_pv"] = int(r["eff_pv"] or 0)
        cur.execute("SELECT COUNT(DISTINCT user_id) AS ucnt FROM user_behaviors")
        beh_users = int(cur.fetchone()["ucnt"] or 0)
    except Exception:
        pass

    n_users, n_items, n_inter = tables["users"], tables["products"], tables["interactions"]
    brand_coverage = product_stats["with_brand"] / max(n_items, 1)
    tag_coverage = product_stats["with_tags"] / max(n_items, 1)
    return to_native({
        "generated_at": now_ms(),
        "brand_coverage": brand_coverage,
        "tag_coverage": tag_coverage,
        "orders_count": orders_count,
        "behaviors": {
            "total": beh_total,
            "active_users": beh_users,
            "funnel": beh_funnel,
            "effective_pv_ratio": round(beh_funnel["effective_pv"] / beh_funnel["pv"], 4) if beh_funnel["pv"] > 0 else 0.0,
            "default_weights": DEFAULT_BEHAVIOR_WEIGHTS,
        },
        "tables": [
            {"name": "products", "label": "商品", "rows": n_items, "desc": "清洗后的美妆商品 · 含派生子分类、品牌、功效标签与 hot_score"},
            {"name": "users", "label": "用户", "rows": n_users, "desc": "真实评论用户 + 冷启动测试账号 + 站内注册用户"},
            {"name": "interactions", "label": "交互", "rows": n_inter, "desc": "评分 / 收藏 / 购买行为 · 毫秒级时间戳"},
            {"name": "item_similarity", "label": "相似度", "rows": tables["item_similarity"], "desc": "离线预计算 Top-20 混合相似邻居 (JSONB)"},
        ],
        "accounts": {
            "registered": acc_stats["registered"],
            "today": acc_stats["today"],
        },
        "sparsity": {
            "density": n_inter / max(n_users * n_items, 1),
            "avg_per_user": n_inter / max(n_users, 1),
            "avg_per_active_user": n_inter / max(act["active_users"], 1),
            "median_per_active_user": act["median_n"],
            "max_per_user": act["max_n"],
            "active_users": act["active_users"],
            "single_ratio": act["one"] / max(act["active_users"], 1),
        },
        "activity": activity,
        "products": {
            "with_price": product_stats["with_price"],
            "price_ratio": product_stats["with_price"] / max(n_items, 1),
            "with_rating": product_stats["with_rating"],
            "with_brand": product_stats["with_brand"],
            "with_tags": product_stats["with_tags"],
            "brand_coverage": brand_coverage,
            "tag_coverage": tag_coverage,
            "max_rating_num": product_stats["max_rating_num"],
        },
        "bayes": {
            "C": product_stats["mean_rating"],
            "m": product_stats["m_quantile"] or 5.0,
        },
        "categories": categories,
        "ratings": ratings,
        "interactions": {
            "positive": inter_stats["positive"],
            "positive_ratio": inter_stats["positive"] / max(n_inter, 1),
            "favorites": inter_stats["favorites"],
            "first_ts": inter_stats["first_ts"],
            "last_ts": inter_stats["last_ts"],
            "positive_threshold": POSITIVE_THRESHOLD,
        },
        "timeline": timeline,
        "similarity": {
            "coverage": tables["item_similarity"] / max(n_items, 1),
            "avg_neighbors": (sim["sampled_pairs"] or 0) / max(sampled_items, 1),
            "avg_score": sim["avg_score"],
            "same_category_ratio": sim["same_category_ratio"],
            "sampled_items": sampled_items,
            "score_buckets": score_buckets,
            "weights": {"cf": 0.6, "content": 0.4},
        },
        "hot_top": hot_top,
    })


@app.get("/api/dashboard/overview")
def dashboard_overview(refresh: bool = False):
    """数据全景：四表规模、子分类分布、用户稀疏度、评分分布、时间跨度与相似度质量。"""
    _ensure_auth()
    with _dashboard_lock:
        cached = _dashboard_cache["data"]
        if cached and not refresh and time.time() - _dashboard_cache["at"] < DASHBOARD_TTL:
            return cached
        t0 = time.time()
        with get_cursor() as cur:
            data = _build_dashboard(cur)
        data["query_ms"] = int((time.time() - t0) * 1000)
        _dashboard_cache.update(at=time.time(), data=data)
        return data


@app.get("/api/dashboard/similarity-sample")
def dashboard_similarity_sample(item_id: Optional[str] = None, limit: int = Query(20, ge=1, le=20)):
    """展示单个商品在 item_similarity 中的离线 Top-K 邻居；不传 item_id 时从热门且有交互的商品中随机抽取。"""
    with get_cursor() as cur:
        if not item_id:
            cur.execute(
                """
                SELECT p.item_id FROM products p
                JOIN item_similarity s ON s.item_id = p.item_id
                WHERE p.rating_num >= 20
                ORDER BY p.hot_score DESC LIMIT 200
                """
            )
            pool = [r["item_id"] for r in cur.fetchall()]
            if not pool:
                raise HTTPException(404, "暂无可展示的相似度样例")
            item_id = random.choice(pool)

        base = fetch_products_by_ids(cur, [item_id]).get(item_id)
        if not base:
            raise HTTPException(404, "商品不存在")
        cur.execute("SELECT similar_items FROM item_similarity WHERE item_id = %s", (item_id,))
        row = cur.fetchone()
        sims = [s for s in ((row["similar_items"] if row else None) or []) if s.get("item_id") != item_id]
        prods = fetch_products_by_ids(cur, [s["item_id"] for s in sims])
        neighbors = []
        for rank, s in enumerate(sims, 1):
            p = prods.get(s["item_id"])
            if p:
                neighbors.append({
                    **p,
                    "rank": rank,
                    "score": float(s["score"]),
                    "same_category": p["sub_category"] == base["sub_category"],
                })
        cur.execute("SELECT COUNT(*) AS n FROM interactions WHERE item_id = %s", (item_id,))
        n_inter = cur.fetchone()["n"]

    return to_native({
        "base": {**base, "interaction_count": n_inter},
        "total_neighbors": len(neighbors),
        "same_category_count": sum(1 for n in neighbors if n["same_category"]),
        "neighbors": neighbors[:limit],
    })


# ----------------------------------------------------------------------------
# 离线评测指标接口
# ----------------------------------------------------------------------------
@app.get("/api/metrics")
def get_metrics(response: Response, refresh: bool = False):
    """返回 Leave-Last-One-Out 离线消融评测实验数据（优先读取 JSON 缓存，兜底查询 eval_results 表）。"""
    def _build():
        if os.path.isfile(EVAL_JSON_PATH):
            with open(EVAL_JSON_PATH, "r", encoding="utf-8") as f:
                return json.load(f)

        with get_cursor() as cur:
            cur.execute(
                """
                SELECT algorithm, k, label, description,
                       hit_rate::float8 AS hit_rate, recall::float8 AS recall,
                       precision::float8 AS precision, ndcg::float8 AS ndcg,
                       mrr::float8 AS mrr, coverage::float8 AS coverage,
                       unique_items, novelty::float8 AS novelty,
                       hit_rate_high::float8 AS hit_rate_high, ndcg_high::float8 AS ndcg_high,
                       hit_rate_low::float8 AS hit_rate_low, ndcg_low::float8 AS ndcg_low,
                       ils::float8 AS ils, pop_bias::float8 AS pop_bias
                FROM eval_results
                ORDER BY k, CASE algorithm
                    WHEN 'Random' THEN 1
                    WHEN 'Popular' THEN 2
                    WHEN 'Content' THEN 3
                    WHEN 'ItemCF' THEN 4
                    WHEN 'SwingSVD' THEN 5
                    WHEN 'Hybrid_v1' THEN 6
                    WHEN 'Hybrid' THEN 7
                    ELSE 8 END
                """
            )
            rows = cur.fetchall()
        return to_native({
            "evaluated_at": None,
            "protocol": "Leave-Last-One-Out (LLOO, Zero Data Leakage)",
            "eval_users": 2000,
            "k_values": [5, 10, 20],
            "metrics": rows,
        })

    return _get_cached_or_build("metrics", refresh, response, _build)


# ----------------------------------------------------------------------------
# 交互反馈闭环
# ----------------------------------------------------------------------------
class InteractionIn(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=64)
    item_id: str = Field(..., min_length=1, max_length=32)
    rating: Optional[float] = Field(None, ge=1, le=5)
    action_type: Literal["rate", "fav", "unfav"] = "rate"


@app.post("/api/interactions")
def create_interaction(body: InteractionIn, auth_uid: Optional[str] = Depends(get_optional_user_id)):
    _ensure_auth()
    _ensure_behaviors()
    ts = now_ms()
    with get_cursor(commit=True) as cur:
        if not user_exists(cur, body.user_id):
            raise HTTPException(404, "用户不存在")
        if get_account(cur, body.user_id) is not None and auth_uid != body.user_id:
            raise HTTPException(403, "该账号为注册用户，请先登录本人账号再操作")
        cur.execute("SELECT 1 FROM products WHERE item_id = %s", (body.item_id,))
        if not cur.fetchone():
            raise HTTPException(404, "商品不存在")

        if body.action_type == "rate":
            if body.rating is None:
                raise HTTPException(422, "打分操作必须提供 rating (1~5)")
            rating = round(body.rating * 2) / 2  # 规整到 0.5 精度
            # 打分只更新评分，不影响收藏状态
            cur.execute(
                """
                INSERT INTO interactions (user_id, item_id, rating, action_type, is_fav, timestamp)
                VALUES (%s, %s, %s, 'rate', FALSE, %s)
                ON CONFLICT (user_id, item_id) DO UPDATE
                SET rating = EXCLUDED.rating, action_type = EXCLUDED.action_type,
                    timestamp = EXCLUDED.timestamp
                RETURNING rating::float8 AS rating, is_fav, action_type
                """,
                (body.user_id, body.item_id, rating, ts),
            )
            row = cur.fetchone()
        elif body.action_type == "fav":
            # v3.0 信号解耦：收藏不再伪造 rating=5.0，仅保留原评分（未评过分为 NULL）并写入 user_behaviors('fav')
            cur.execute(
                """
                INSERT INTO interactions (user_id, item_id, rating, action_type, is_fav, timestamp)
                VALUES (%s, %s, NULL, 'fav', TRUE, %s)
                ON CONFLICT (user_id, item_id) DO UPDATE
                SET is_fav = TRUE, action_type = 'fav', timestamp = EXCLUDED.timestamp
                RETURNING rating::float8 AS rating, is_fav, action_type
                """,
                (body.user_id, body.item_id, ts),
            )
            row = cur.fetchone()
            _record_behavior(cur, body.user_id, body.item_id, "fav", ts=ts)
        else:  # unfav
            cur.execute(
                """
                UPDATE interactions SET is_fav = FALSE, action_type = 'unfav', timestamp = %s
                WHERE user_id = %s AND item_id = %s
                RETURNING rating::float8 AS rating, is_fav, action_type
                """,
                (ts, body.user_id, body.item_id),
            )
            row = cur.fetchone()
            cur.execute(
                "DELETE FROM user_behaviors WHERE user_id = %s AND item_id = %s AND behavior_type = 'fav'",
                (body.user_id, body.item_id),
            )
        total = interaction_count(cur, body.user_id)

    _dashboard_cache["at"] = 0.0
    return to_native({
        "success": True,
        "user_id": body.user_id,
        "item_id": body.item_id,
        "user_rating": row["rating"] if row else None,
        "user_is_fav": row["is_fav"] if row else False,
        "user_action": row["action_type"] if row else None,
        "timestamp": ts,
        "interaction_count": total,
    })


# ----------------------------------------------------------------------------
# v3.0 隐式多行为事件流上报与负反馈管理（pv / fav / cart / buy / dislike）
# ----------------------------------------------------------------------------
class BehaviorIn(BaseModel):
    user_id: str = Field(..., min_length=1, max_length=64)
    item_id: str = Field(..., min_length=1, max_length=32)
    behavior_type: Literal["pv", "fav", "cart", "buy", "dislike"]
    dwell_ms: int = Field(0, ge=0, le=3_600_000)
    session_id: str = Field("", max_length=64)
    meta: Optional[dict] = None


class BehaviorBatchIn(BaseModel):
    events: list[BehaviorIn] = Field(default_factory=list, max_length=50)


@app.post("/api/behaviors")
def create_behavior(body: BehaviorIn, auth_uid: Optional[str] = Depends(get_optional_user_id)):
    """上报单条隐式行为或显式不感兴趣事件（注册账号校验本人令牌，体验/冷启动账号直接放行）。"""
    _ensure_auth()
    _ensure_behaviors()
    ts = now_ms()
    with get_cursor(commit=True) as cur:
        if not user_exists(cur, body.user_id):
            raise HTTPException(404, "用户不存在")
        if get_account(cur, body.user_id) is not None and auth_uid != body.user_id:
            raise HTTPException(403, "该账号为注册用户，请先登录本人账号再操作")
        cur.execute("SELECT 1 FROM products WHERE item_id = %s", (body.item_id,))
        if not cur.fetchone():
            raise HTTPException(404, "商品不存在")
        saved = _record_behavior(
            cur,
            user_id=body.user_id,
            item_id=body.item_id,
            behavior_type=body.behavior_type,
            dwell_ms=body.dwell_ms,
            session_id=body.session_id,
            meta=body.meta,
            ts=ts,
        )
        total = interaction_count(cur, body.user_id)
    _dashboard_cache["at"] = 0.0
    return to_native({
        "success": True,
        **saved,
        "user_id": body.user_id,
        "item_id": body.item_id,
        "interaction_count": total,
    })


@app.post("/api/behaviors/batch")
async def create_behavior_batch(request: Request, auth_uid: Optional[str] = Depends(get_optional_user_id)):
    """批量/离页 Beacon 上报（同时兼容 application/json 与 navigator.sendBeacon 的 text/plain）。"""
    _ensure_auth()
    _ensure_behaviors()
    try:
        raw_bytes = await request.body()
        payload = json.loads(raw_bytes.decode("utf-8")) if raw_bytes else {}
    except Exception:
        raise HTTPException(400, "无效的 JSON 行为负载")

    if isinstance(payload, dict) and "events" in payload:
        batch = BehaviorBatchIn(**payload)
        events = batch.events
    elif isinstance(payload, dict) and "behavior_type" in payload:
        events = [BehaviorIn(**payload)]
    elif isinstance(payload, list):
        events = [BehaviorIn(**ev) for ev in payload[:50]]
    else:
        raise HTTPException(422, "缺少有效的 events 行为列表")

    ts = now_ms()
    accepted = 0
    with get_cursor(commit=True) as cur:
        checked_users: dict[str, bool] = {}
        item_ids = list({ev.item_id for ev in events})
        if not item_ids:
            return {"success": True, "accepted": 0}
        cur.execute("SELECT item_id FROM products WHERE item_id = ANY(%s)", (item_ids,))
        valid_items = {r["item_id"] for r in cur.fetchall()}

        for ev in events:
            if ev.item_id not in valid_items:
                continue
            uid = ev.user_id
            if uid not in checked_users:
                ok = user_exists(cur, uid) and (get_account(cur, uid) is None or auth_uid == uid)
                checked_users[uid] = ok
            if not checked_users[uid]:
                continue
            _record_behavior(
                cur,
                user_id=uid,
                item_id=ev.item_id,
                behavior_type=ev.behavior_type,
                dwell_ms=ev.dwell_ms,
                session_id=ev.session_id,
                meta=ev.meta,
                ts=ts,
            )
            accepted += 1

    if accepted:
        _dashboard_cache["at"] = 0.0
    return {"success": True, "accepted": accepted}


@app.delete("/api/behaviors/dislike/{item_id}")
def undo_dislike(
    item_id: str,
    user_id: Optional[str] = Query(None, max_length=64),
    auth_uid: Optional[str] = Depends(get_optional_user_id),
):
    """撤销对某商品的「不感兴趣」标记。"""
    _ensure_auth()
    _ensure_behaviors()
    target_uid = (user_id or auth_uid or "").strip()
    if not target_uid:
        raise HTTPException(422, "请提供 user_id 或登录令牌")
    with get_cursor(commit=True) as cur:
        if not user_exists(cur, target_uid):
            raise HTTPException(404, "用户不存在")
        if get_account(cur, target_uid) is not None and auth_uid != target_uid:
            raise HTTPException(403, "该账号为注册用户，请先登录本人账号再操作")
        cur.execute(
            "DELETE FROM user_behaviors WHERE user_id = %s AND item_id = %s AND behavior_type = 'dislike'",
            (target_uid, item_id),
        )
        removed = cur.rowcount
    _dashboard_cache["at"] = 0.0
    return {"success": True, "user_id": target_uid, "item_id": item_id, "removed": removed}


# ----------------------------------------------------------------------------
# 云端购物车 / 收货地址簿 / 模拟订单（均需登录 Bearer）
# ----------------------------------------------------------------------------
class CartItemIn(BaseModel):
    item_id: str = Field(..., min_length=1, max_length=32)
    qty: int = Field(1, ge=1, le=99)


class CartPutIn(BaseModel):
    qty: int = Field(..., ge=0, le=99)


class CartSyncIn(BaseModel):
    items: list[CartItemIn] = Field(default_factory=list, max_length=50)


class AddressIn(BaseModel):
    label: str = Field("默认", max_length=32)
    recipient: str = Field(..., min_length=1, max_length=64)
    region: str = Field(..., min_length=1, max_length=64)
    detail: str = Field("", max_length=255)
    zip_code: str = Field("", max_length=20)
    phone: str = Field("", max_length=32)
    is_default: bool = False


class OrderIn(BaseModel):
    address_id: Optional[int] = None
    address_snapshot: Optional[dict] = None
    items: Optional[list[CartItemIn]] = None


def _fetch_cart_items(cur, user_id: str) -> list[dict]:
    cur.execute(
        f"SELECT {LIST_COLUMNS}, c.qty, c.updated_at "
        "FROM user_cart c JOIN products p ON p.item_id = c.item_id "
        "WHERE c.user_id = %s ORDER BY c.updated_at DESC, c.item_id",
        (user_id,),
    )
    return cur.fetchall()


def _fetch_addresses(cur, user_id: str) -> list[dict]:
    cur.execute(
        "SELECT id, user_id, label, recipient, region, detail, zip_code, phone, is_default, created_at "
        "FROM user_addresses WHERE user_id = %s ORDER BY is_default DESC, id DESC",
        (user_id,),
    )
    return cur.fetchall()


@app.get("/api/cart")
def get_cart(auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    with get_cursor() as cur:
        items = _fetch_cart_items(cur, auth_uid)
    return to_native({"items": items})


@app.put("/api/cart/{item_id}")
def put_cart_item(item_id: str, body: CartPutIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    _ensure_behaviors()
    ts = now_ms()
    with get_cursor(commit=True) as cur:
        if body.qty <= 0:
            cur.execute("DELETE FROM user_cart WHERE user_id = %s AND item_id = %s", (auth_uid, item_id))
        else:
            cur.execute("SELECT 1 FROM products WHERE item_id = %s", (item_id,))
            if not cur.fetchone():
                raise HTTPException(404, "商品不存在")
            cur.execute(
                """
                INSERT INTO user_cart (user_id, item_id, qty, updated_at)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (user_id, item_id) DO UPDATE
                SET qty = EXCLUDED.qty, updated_at = EXCLUDED.updated_at
                """,
                (auth_uid, item_id, min(99, body.qty), ts),
            )
            _record_behavior(cur, auth_uid, item_id, "cart", meta={"qty": min(99, body.qty)}, ts=ts)
        items = _fetch_cart_items(cur, auth_uid)
    return to_native({"items": items})


@app.post("/api/cart/sync")
def sync_cart(body: CartSyncIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    _ensure_behaviors()
    ts = now_ms()
    with get_cursor(commit=True) as cur:
        if body.items:
            merged: dict[str, int] = {}
            for it in body.items:
                merged[it.item_id] = min(99, merged.get(it.item_id, 0) + it.qty)
            cur.execute("SELECT item_id FROM products WHERE item_id = ANY(%s)", (list(merged.keys()),))
            valid_ids = {r["item_id"] for r in cur.fetchall()}
            for iid, qty in merged.items():
                if iid not in valid_ids:
                    continue
                cur.execute(
                    """
                    INSERT INTO user_cart (user_id, item_id, qty, updated_at)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (user_id, item_id) DO UPDATE
                    SET qty = LEAST(99, GREATEST(user_cart.qty, EXCLUDED.qty)),
                        updated_at = EXCLUDED.updated_at
                    """,
                    (auth_uid, iid, qty, ts),
                )
                _record_behavior(cur, auth_uid, iid, "cart", meta={"qty": qty, "source": "sync"}, ts=ts)
        items = _fetch_cart_items(cur, auth_uid)
    return to_native({"items": items})


@app.delete("/api/cart")
def clear_cart(auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    with get_cursor(commit=True) as cur:
        cur.execute("DELETE FROM user_cart WHERE user_id = %s", (auth_uid,))
    return {"success": True, "items": []}


@app.get("/api/addresses")
def list_addresses(auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    with get_cursor() as cur:
        items = _fetch_addresses(cur, auth_uid)
    return to_native({"items": items})


@app.post("/api/addresses")
def create_address(body: AddressIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    recipient = body.recipient.strip()
    region = body.region.strip()
    if not recipient or not region:
        raise HTTPException(422, "收件人与所在地区不能为空")
    ts = now_ms()
    with get_cursor(commit=True) as cur:
        cur.execute("SELECT COUNT(*) AS cnt FROM user_addresses WHERE user_id = %s", (auth_uid,))
        existing_cnt = cur.fetchone()["cnt"]
        is_def = bool(body.is_default or existing_cnt == 0)
        if is_def:
            cur.execute("UPDATE user_addresses SET is_default = FALSE WHERE user_id = %s", (auth_uid,))
        cur.execute(
            """
            INSERT INTO user_addresses (user_id, label, recipient, region, detail, zip_code, phone, is_default, created_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id, user_id, label, recipient, region, detail, zip_code, phone, is_default, created_at
            """,
            (
                auth_uid,
                (body.label or "默认").strip()[:32],
                recipient,
                region,
                (body.detail or "").strip(),
                (body.zip_code or "").strip(),
                (body.phone or "").strip(),
                is_def,
                ts,
            ),
        )
        created = cur.fetchone()
        all_addrs = _fetch_addresses(cur, auth_uid)
    return to_native({**created, "items": all_addrs})


@app.put("/api/addresses/{addr_id}")
def update_address(addr_id: int, body: AddressIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    recipient = body.recipient.strip()
    region = body.region.strip()
    if not recipient or not region:
        raise HTTPException(422, "收件人与所在地区不能为空")
    with get_cursor(commit=True) as cur:
        cur.execute("SELECT id FROM user_addresses WHERE id = %s AND user_id = %s", (addr_id, auth_uid))
        if not cur.fetchone():
            raise HTTPException(404, "收货地址不存在")
        if body.is_default:
            cur.execute("UPDATE user_addresses SET is_default = FALSE WHERE user_id = %s", (auth_uid,))
        cur.execute(
            """
            UPDATE user_addresses
            SET label = %s, recipient = %s, region = %s, detail = %s,
                zip_code = %s, phone = %s, is_default = %s
            WHERE id = %s AND user_id = %s
            RETURNING id, user_id, label, recipient, region, detail, zip_code, phone, is_default, created_at
            """,
            (
                (body.label or "默认").strip()[:32],
                recipient,
                region,
                (body.detail or "").strip(),
                (body.zip_code or "").strip(),
                (body.phone or "").strip(),
                bool(body.is_default),
                addr_id,
                auth_uid,
            ),
        )
        updated = cur.fetchone()
        all_addrs = _fetch_addresses(cur, auth_uid)
    return to_native({**updated, "items": all_addrs})


@app.delete("/api/addresses/{addr_id}")
def delete_address(addr_id: int, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    with get_cursor(commit=True) as cur:
        cur.execute(
            "DELETE FROM user_addresses WHERE id = %s AND user_id = %s RETURNING is_default",
            (addr_id, auth_uid),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "收货地址不存在")
        if row["is_default"]:
            cur.execute(
                "UPDATE user_addresses SET is_default = TRUE "
                "WHERE id = (SELECT id FROM user_addresses WHERE user_id = %s ORDER BY id DESC LIMIT 1)",
                (auth_uid,),
            )
    return {"success": True, "id": addr_id}


@app.post("/api/orders")
def create_order(body: OrderIn, auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    _ensure_behaviors()
    ts = now_ms()
    order_id = f"ORD{time.strftime('%Y%m%d')}{secrets.token_hex(4).upper()}"
    with get_cursor(commit=True) as cur:
        # 1. 确定结算商品
        from_cart = not body.items
        if body.items:
            qty_map: dict[str, int] = {}
            for it in body.items:
                qty_map[it.item_id] = min(99, qty_map.get(it.item_id, 0) + it.qty)
            req_items = [{"item_id": iid, "qty": q} for iid, q in qty_map.items()]
        else:
            cur.execute("SELECT item_id, qty FROM user_cart WHERE user_id = %s", (auth_uid,))
            req_items = cur.fetchall()
            if not req_items:
                raise HTTPException(400, "购物车为空，无法提交订单")

        item_ids = [r["item_id"] for r in req_items]
        cur.execute(
            "SELECT item_id, title, COALESCE(title_zh, title) AS title_zh, image_url, price::float8 AS price "
            "FROM products WHERE item_id = ANY(%s)",
            (item_ids,),
        )
        prod_map = {r["item_id"]: r for r in cur.fetchall()}
        order_lines = []
        total_amount = 0.0
        item_count = 0
        for r in req_items:
            p = prod_map.get(r["item_id"])
            if not p:
                continue
            qty = int(r["qty"])
            unit_price = round(float(p["price"]), 2) if p["price"] is not None else 0.0
            total_amount += unit_price * qty
            item_count += qty
            order_lines.append({
                "item_id": p["item_id"],
                "title": p["title"],
                "title_zh": p["title_zh"],
                "image_url": p["image_url"],
                "unit_price": unit_price,
                "qty": qty,
            })

        if not order_lines:
            raise HTTPException(400, "订单内无有效商品")
        total_amount = round(total_amount, 2)

        # 2. 解析收货地址快照
        addr_snap: Optional[dict] = None
        if body.address_id is not None:
            cur.execute(
                "SELECT id, label, recipient, region, detail, zip_code, phone "
                "FROM user_addresses WHERE id = %s AND user_id = %s",
                (body.address_id, auth_uid),
            )
            addr_row = cur.fetchone()
            if not addr_row:
                raise HTTPException(404, "所选收货地址不存在")
            addr_snap = dict(addr_row)
        elif body.address_snapshot:
            addr_snap = dict(body.address_snapshot)
        else:
            cur.execute(
                "SELECT id, label, recipient, region, detail, zip_code, phone "
                "FROM user_addresses WHERE user_id = %s ORDER BY is_default DESC, id DESC LIMIT 1",
                (auth_uid,),
            )
            addr_row = cur.fetchone()
            if addr_row:
                addr_snap = dict(addr_row)
            else:
                cur.execute("SELECT username FROM users WHERE user_id = %s", (auth_uid,))
                u_row = cur.fetchone()
                addr_snap = {
                    "label": "默认",
                    "recipient": (u_row["username"] if u_row else "收件人"),
                    "region": "中国大陆",
                    "detail": "",
                    "zip_code": "",
                    "phone": "",
                }

        # 3. 写入 orders & order_items
        cur.execute(
            """
            INSERT INTO orders (order_id, user_id, total_amount, item_count, address_snapshot, status, created_at)
            VALUES (%s, %s, %s, %s, %s::jsonb, '已支付', %s)
            """,
            (order_id, auth_uid, total_amount, item_count, json.dumps(addr_snap, ensure_ascii=False), ts),
        )
        for line in order_lines:
            cur.execute(
                """
                INSERT INTO order_items (order_id, item_id, title, title_zh, image_url, unit_price, qty)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    order_id,
                    line["item_id"],
                    line["title"],
                    line["title_zh"],
                    line["image_url"],
                    line["unit_price"],
                    line["qty"],
                ),
            )
            # v3.0 信号解耦：下单只写入隐式购买事件 buy，不再向 interactions 伪造 rating=5.0
            _record_behavior(
                cur,
                user_id=auth_uid,
                item_id=line["item_id"],
                behavior_type="buy",
                meta={"order_id": order_id, "qty": line["qty"], "unit_price": line["unit_price"]},
                ts=ts,
            )

        # 4. 清理已结算购物车
        if from_cart:
            cur.execute("DELETE FROM user_cart WHERE user_id = %s", (auth_uid,))
        else:
            cur.execute(
                "DELETE FROM user_cart WHERE user_id = %s AND item_id = ANY(%s)",
                (auth_uid, [l["item_id"] for l in order_lines]),
            )

    _dashboard_cache["at"] = 0.0
    return to_native({
        "order_id": order_id,
        "total_amount": total_amount,
        "item_count": item_count,
        "status": "已支付",
        "created_at": ts,
        "address_snapshot": addr_snap,
        "items": order_lines,
    })


@app.get("/api/orders")
def list_orders(auth_uid: str = Depends(require_user_id)):
    _ensure_auth()
    with get_cursor() as cur:
        cur.execute(
            "SELECT order_id, total_amount::float8 AS total_amount, item_count, "
            "address_snapshot, status, created_at "
            "FROM orders WHERE user_id = %s ORDER BY created_at DESC LIMIT 50",
            (auth_uid,),
        )
        orders_rows = cur.fetchall()
        if not orders_rows:
            return {"items": []}
        order_ids = [o["order_id"] for o in orders_rows]
        cur.execute(
            "SELECT order_id, item_id, title, COALESCE(title_zh, title) AS title_zh, "
            "image_url, unit_price::float8 AS unit_price, qty "
            "FROM order_items WHERE order_id = ANY(%s) ORDER BY id ASC",
            (order_ids,),
        )
        by_oid: dict[str, list[dict]] = {}
        for it in cur.fetchall():
            oid = it.pop("order_id")
            by_oid.setdefault(oid, []).append(it)
        for o in orders_rows:
            o["items"] = by_oid.get(o["order_id"], [])
    return to_native({"items": orders_rows})


# 静态资源（放在最后挂载，避免覆盖 API 路由）
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
