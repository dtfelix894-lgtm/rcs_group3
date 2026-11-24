"""
账号认证、密码哈希、HMAC-SHA256 签名令牌与登录限流（仅依赖 Python 标准库与 FastAPI）。
"""
import base64
import hashlib
import hmac
import json
import re
import secrets
import threading
import time
from typing import Optional

from fastapi import Depends, Header, HTTPException

import config

ALLOWED_CATEGORIES = [
    "美甲",
    "口腔护理",
    "香水香氛",
    "剃须脱毛",
    "假发发饰",
    "美发护发",
    "彩妆",
    "身体沐浴",
    "护肤",
    "美容工具及其他",
]
_ALLOWED_CATEGORY_SET = set(ALLOWED_CATEGORIES)

AUTH_DDL = """
CREATE TABLE IF NOT EXISTS user_accounts (
    user_id VARCHAR(64) PRIMARY KEY REFERENCES users(user_id) ON DELETE CASCADE,
    login_name VARCHAR(32) NOT NULL,
    password_hash TEXT NOT NULL,
    preferred_categories TEXT[] NOT NULL DEFAULT '{}',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    last_login_at TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_user_accounts_login ON user_accounts (LOWER(login_name));
CREATE INDEX IF NOT EXISTS idx_user_accounts_created ON user_accounts (created_at);
"""

PBKDF2_ITERATIONS = 200_000
LOGIN_NAME_RE = re.compile(r"^[A-Za-z0-9_]{3,20}$")

RATE_LIMIT_WINDOW = 60
RATE_LIMIT_MAX = 5
_login_failures: dict[str, list[float]] = {}
_rate_lock = threading.Lock()


def ensure_auth_schema(cur) -> None:
    """幂等创建 user_accounts 表及索引。"""
    cur.execute(AUTH_DDL)


def hash_password(password: str) -> str:
    """生成 pbkdf2_sha256$迭代次数$salt_hex$hash_hex 格式的密码摘要。"""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """使用常量时间比较校验密码。"""
    try:
        scheme, iters_s, salt_hex, digest_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        iters = int(iters_s)
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(digest_hex)
    except (ValueError, TypeError):
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters)
    return hmac.compare_digest(actual, expected)


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _b64url_decode(text: str) -> bytes:
    padding = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + padding)


def _sign_payload(payload_b64: str) -> str:
    sig = hmac.new(
        config.AUTH_SECRET.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _b64url_encode(sig)


def create_token(user_id: str) -> str:
    """签发无状态 HMAC-SHA256 令牌（payload.signature）。"""
    ttl_seconds = max(int(config.TOKEN_TTL_DAYS), 1) * 86400
    payload = {"uid": user_id, "exp": int(time.time()) + ttl_seconds}
    payload_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    return f"{payload_b64}.{_sign_payload(payload_b64)}"


def decode_token(token: str) -> Optional[str]:
    """校验签名与有效期，合法则返回 user_id，否则返回 None。"""
    if not token or "." not in token:
        return None
    parts = token.split(".")
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    if not payload_b64 or not sig_b64:
        return None
    expected_sig = _sign_payload(payload_b64)
    if not hmac.compare_digest(sig_b64, expected_sig):
        return None
    try:
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
        uid = payload.get("uid")
        exp = int(payload.get("exp", 0))
    except (ValueError, TypeError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    if not isinstance(uid, str) or not uid or exp < int(time.time()):
        return None
    return uid


def get_optional_user_id(authorization: Optional[str] = Header(None)) -> Optional[str]:
    """从 Authorization: Bearer <token> 解析当前登录用户 ID；缺失或无效返回 None。"""
    if not authorization:
        return None
    parts = authorization.strip().split(None, 1)
    if len(parts) != 2 or parts[0].lower() != "bearer":
        return None
    return decode_token(parts[1].strip())


def require_user_id(user_id: Optional[str] = Depends(get_optional_user_id)) -> str:
    """强制要求有效登录令牌，未登录或过期统一返回 401。"""
    if not user_id:
        raise HTTPException(401, "登录已失效，请重新登录")
    return user_id


def validate_login_name(login_name: str) -> str:
    name = (login_name or "").strip()
    if not LOGIN_NAME_RE.match(name):
        raise HTTPException(422, "用户名需为 3~20 位字母、数字或下划线")
    return name


def validate_password(password: str) -> str:
    if not isinstance(password, str) or len(password) < 6 or len(password) > 64:
        raise HTTPException(422, "密码长度需在 6~64 位之间")
    return password


def validate_nickname(nickname: Optional[str], fallback: str) -> str:
    nick = (nickname or "").strip()
    if not nick:
        return fallback
    if len(nick) > 20:
        raise HTTPException(422, "昵称长度不能超过 20 个字符")
    return nick


def validate_profile_nickname(nickname: str) -> str:
    nick = (nickname or "").strip()
    if not nick:
        raise HTTPException(422, "昵称不能为空")
    if len(nick) > 20:
        raise HTTPException(422, "昵称长度不能超过 20 个字符")
    return nick


def validate_preferences(categories: Optional[list[str]]) -> list[str]:
    if not categories:
        return []
    deduped: list[str] = []
    seen: set[str] = set()
    for raw in categories:
        c = (raw or "").strip()
        if c not in _ALLOWED_CATEGORY_SET:
            raise HTTPException(422, f"不支持的美妆分类：{c}")
        if c not in seen:
            seen.add(c)
            deduped.append(c)
    if len(deduped) > 3:
        raise HTTPException(422, "最多选择 3 个兴趣偏好分类")
    return deduped


def _rate_key(ip: str, login_name: str) -> str:
    return f"{ip or 'unknown'}|{(login_name or '').strip().lower()}"


def check_login_rate_limit(ip: str, login_name: str) -> None:
    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW
    key = _rate_key(ip, login_name)
    with _rate_lock:
        recent = [ts for ts in _login_failures.get(key, []) if ts > cutoff]
        if recent:
            _login_failures[key] = recent
        else:
            _login_failures.pop(key, None)
        if len(recent) >= RATE_LIMIT_MAX:
            raise HTTPException(429, "尝试过于频繁，请 1 分钟后再试")


def record_login_failure(ip: str, login_name: str) -> None:
    now = time.time()
    cutoff = now - RATE_LIMIT_WINDOW
    key = _rate_key(ip, login_name)
    with _rate_lock:
        recent = [ts for ts in _login_failures.get(key, []) if ts > cutoff]
        recent.append(now)
        _login_failures[key] = recent


def clear_login_failures(ip: str, login_name: str) -> None:
    key = _rate_key(ip, login_name)
    with _rate_lock:
        _login_failures.pop(key, None)
