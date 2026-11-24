"""
商品图片可达性并发抽样检测脚本：
- 支持 `--sample N`（默认 200，按热度优先抽样检测，避免全量阻塞外网）
- 优先使用 HTTP HEAD 检测，遇到 403/405/501 等不支持 HEAD 的 CDN 自动回退为轻量 Range GET
- 将检测结果批量写回 PostgreSQL `products.image_ok`
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import os
import sys
import time
import urllib.error
import urllib.request

import psycopg2
from psycopg2.extras import execute_values

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

import config

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
)


def _request_ok(url: str, method: str, timeout: float) -> tuple[bool, int | None]:
    headers = {"User-Agent": USER_AGENT}
    if method == "GET":
        headers["Range"] = "bytes=0-1023"
    req = urllib.request.Request(url, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            ctype = (resp.headers.get("Content-Type") or "").lower()
            if status in (200, 206):
                if ctype and not (ctype.startswith("image/") or "octet-stream" in ctype):
                    return False, status
                return True, status
            return False, status
    except urllib.error.HTTPError as exc:
        return False, exc.code
    except Exception:
        return False, None


def check_one(item_id: str, url: str, timeout: float) -> tuple[str, bool]:
    if not url or not url.startswith(("http://", "https://")):
        return item_id, False
    ok, status = _request_ok(url, "HEAD", timeout)
    if ok:
        return item_id, True
    # 部分图床/CDN 禁止 HEAD，使用轻量 GET 兜底验证
    if status in (403, 405, 501, None):
        ok_get, _ = _request_ok(url, "GET", timeout)
        return item_id, ok_get
    return item_id, False


def main():
    parser = argparse.ArgumentParser(description="并发抽样检测商品图片可达性并回写 products.image_ok")
    parser.add_argument("--sample", type=int, default=200, help="抽样商品数（默认 200；<=0 表示全量）")
    parser.add_argument("--workers", type=int, default=24, help="并发线程数（默认 24）")
    parser.add_argument("--timeout", type=float, default=5.0, help="单张图片请求超时秒数（默认 5.0）")
    args = parser.parse_args()

    t0 = time.time()
    conn = psycopg2.connect(**config.get_db_params())
    try:
        with conn.cursor() as cur:
            if args.sample > 0:
                cur.execute(
                    """
                    SELECT item_id, image_url
                    FROM products
                    ORDER BY hot_score DESC NULLS LAST, item_id
                    LIMIT %s;
                    """,
                    (args.sample,),
                )
            else:
                cur.execute("SELECT item_id, image_url FROM products ORDER BY item_id;")
            targets = cur.fetchall()

        total = len(targets)
        if total == 0:
            print("未找到待检测商品。")
            return

        print(
            f"[{time.strftime('%H:%M:%S')}] 开始并发检测 {total} 条商品图片可达性 "
            f"(workers={args.workers}, timeout={args.timeout}s)...",
            flush=True,
        )

        results: list[tuple[str, bool]] = []
        with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            futures = [pool.submit(check_one, iid, url, args.timeout) for iid, url in targets]
            for fut in as_completed(futures):
                results.append(fut.result())

        ok_cnt = sum(1 for _, ok in results if ok)
        fail_cnt = total - ok_cnt

        with conn.cursor() as cur:
            execute_values(
                cur,
                "UPDATE products AS p SET image_ok = v.image_ok "
                "FROM (VALUES %s) AS v(item_id, image_ok) WHERE p.item_id = v.item_id;",
                results,
                template="(%s, %s::boolean)",
                page_size=1000,
            )
        conn.commit()

        print(
            f"[{time.strftime('%H:%M:%S')}] 检测完成，耗时 {time.time() - t0:.2f}s | "
            f"总数: {total}, 可达(image_ok=TRUE): {ok_cnt} ({ok_cnt / total * 100:.1f}%), "
            f"不可达(image_ok=FALSE): {fail_cnt}",
            flush=True,
        )
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


if __name__ == "__main__":
    main()
