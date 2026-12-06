"""
增量数据库迁移脚本（幂等执行，严禁 TRUNCATE/DROP 现有数据）：
1. 启用 pg_trgm 扩展
2. 为 products 表增加 brand、tags、image_ok 列及 GIN/B-Tree/部分索引
3. 创建业务持久化表：user_cart, user_addresses, orders, order_items 及索引
4. 为 eval_results 表增加 ils、pop_bias 列
"""
import os
import sys
import time

import psycopg2

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config

DDL_ENHANCEMENTS = """
CREATE EXTENSION IF NOT EXISTS pg_trgm;

-- products 增量列
ALTER TABLE products ADD COLUMN IF NOT EXISTS brand VARCHAR(64) DEFAULT '';
ALTER TABLE products ADD COLUMN IF NOT EXISTS tags TEXT[] DEFAULT '{}';
ALTER TABLE products ADD COLUMN IF NOT EXISTS image_ok BOOLEAN DEFAULT TRUE;

-- products 增量索引
CREATE INDEX IF NOT EXISTS idx_products_title_zh_trgm ON products USING gin (title_zh gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_products_title_trgm ON products USING gin (title gin_trgm_ops);
CREATE INDEX IF NOT EXISTS idx_products_brand ON products (brand);
CREATE INDEX IF NOT EXISTS idx_products_tags_gin ON products USING gin (tags);
CREATE INDEX IF NOT EXISTS idx_products_price_not_null ON products (price) WHERE price IS NOT NULL AND price > 0;

-- 业务持久化表：云端购物车
CREATE TABLE IF NOT EXISTS user_cart (
    user_id VARCHAR(64) NOT NULL,
    item_id VARCHAR(32) NOT NULL,
    qty INT NOT NULL DEFAULT 1 CHECK (qty >= 1 AND qty <= 99),
    updated_at BIGINT NOT NULL,
    PRIMARY KEY (user_id, item_id)
);

-- 业务持久化表：收货地址簿
CREATE TABLE IF NOT EXISTS user_addresses (
    id SERIAL PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    label VARCHAR(32) DEFAULT '默认',
    recipient VARCHAR(64) NOT NULL,
    region VARCHAR(64) NOT NULL,
    detail VARCHAR(255) DEFAULT '',
    zip_code VARCHAR(20) DEFAULT '',
    phone VARCHAR(32) DEFAULT '',
    is_default BOOLEAN NOT NULL DEFAULT FALSE,
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_user_addresses_uid ON user_addresses (user_id, is_default DESC, id DESC);

-- 业务持久化表：订单主表与明细表
CREATE TABLE IF NOT EXISTS orders (
    order_id VARCHAR(32) PRIMARY KEY,
    user_id VARCHAR(64) NOT NULL,
    total_amount NUMERIC(10,2) NOT NULL,
    item_count INT NOT NULL,
    address_snapshot JSONB NOT NULL,
    status VARCHAR(24) NOT NULL DEFAULT '已支付',
    created_at BIGINT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_uid_time ON orders (user_id, created_at DESC);

CREATE TABLE IF NOT EXISTS order_items (
    id SERIAL PRIMARY KEY,
    order_id VARCHAR(32) NOT NULL REFERENCES orders(order_id) ON DELETE CASCADE,
    item_id VARCHAR(32) NOT NULL,
    title TEXT NOT NULL,
    title_zh TEXT,
    image_url TEXT,
    unit_price NUMERIC(10,2) NOT NULL,
    qty INT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_order_items_oid ON order_items (order_id);

-- 允许 interactions.rating 为空，支持仅收藏(fav)不伪造显式评分
ALTER TABLE interactions ALTER COLUMN rating DROP NOT NULL;

-- 隐式多行为事件流表（v3.0：与显式评分 interactions 解耦）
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

-- 评测结果表（若尚未由 evaluate.py 创建则先建表再补充增量列）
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
"""


def apply_enhancements(cur) -> None:
    """幂等执行增强扩展、列、索引及业务表 DDL。"""
    cur.execute(DDL_ENHANCEMENTS)


def main():
    t0 = time.time()
    conn = psycopg2.connect(**config.get_db_params())
    try:
        with conn.cursor() as cur:
            apply_enhancements(cur)
        conn.commit()

        with conn.cursor() as cur:
            cur.execute("SELECT extname, extversion FROM pg_extension WHERE extname = 'pg_trgm';")
            ext = cur.fetchone()
            cur.execute(
                """
                SELECT indexname
                FROM pg_indexes
                WHERE schemaname = 'public'
                  AND tablename IN ('products', 'user_addresses', 'orders', 'order_items', 'user_behaviors')
                  AND indexname IN (
                      'idx_products_title_zh_trgm',
                      'idx_products_title_trgm',
                      'idx_products_brand',
                      'idx_products_tags_gin',
                      'idx_products_price_not_null',
                      'idx_user_addresses_uid',
                      'idx_orders_uid_time',
                      'idx_order_items_oid',
                      'idx_user_behaviors_uid_time',
                      'idx_user_behaviors_uid_type_time',
                      'idx_user_behaviors_item_type'
                  )
                ORDER BY indexname;
                """
            )
            indexes = [r[0] for r in cur.fetchall()]
            cur.execute(
                """
                SELECT table_name
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name IN ('user_cart', 'user_addresses', 'orders', 'order_items', 'user_behaviors')
                ORDER BY table_name;
                """
            )
            tables = [r[0] for r in cur.fetchall()]
            cur.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_name = 'eval_results' AND column_name IN ('ils', 'pop_bias')
                ORDER BY column_name;
                """
            )
            eval_cols = [r[0] for r in cur.fetchall()]

        print(f"pg_trgm: {ext}")
        print(f"新增业务表 ({len(tables)}): {tables}")
        print(f"新增索引 ({len(indexes)}): {indexes}")
        print(f"eval_results 新增列: {eval_cols}")
        print(f"迁移完成，耗时 {time.time() - t0:.2f}s")
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
