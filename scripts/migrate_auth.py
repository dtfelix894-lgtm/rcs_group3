"""
增量迁移脚本：创建或校验 user_accounts 表及索引（可重复安全执行，不影响现有 41 万历史用户数据）。
"""
import os
import sys

import psycopg2

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config
from app.auth import ensure_auth_schema


def main():
    conn = psycopg2.connect(**config.get_db_params())
    try:
        with conn.cursor() as cur:
            ensure_auth_schema(cur)
        conn.commit()
        print("user_accounts 表已就绪")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
