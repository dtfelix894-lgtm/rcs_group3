import csv
import glob
import gzip
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional, Set

import pandas as pd

if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

MAX_RATINGS = 500_000


def parse_price(val: Any) -> Optional[float]:
    """将价格统一解析为浮点数；缺失或非数字返回 None（CSV 中输出为空值）。"""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        if math.isnan(val) or math.isinf(val):
            return None
        return round(float(val), 2)
    if isinstance(val, str):
        cleaned = val.strip().replace(",", "").replace("$", "")
        if not cleaned:
            return None
        try:
            num = float(cleaned)
            return None if (math.isnan(num) or math.isinf(num)) else round(num, 2)
        except ValueError:
            match = re.search(r"\d+(?:\.\d+)?", cleaned)
            if match:
                num = float(match.group(0))
                return None if (math.isnan(num) or math.isinf(num)) else round(num, 2)
    return None


def parse_float(val: Any) -> Optional[float]:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)
        return None if (math.isnan(num) or math.isinf(num)) else num
    except (ValueError, TypeError):
        return None


def parse_int(val: Any) -> Optional[int]:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(float(val))
    except (ValueError, TypeError):
        return None


def parse_category(main_category: Any, categories: Any) -> str:
    """优先取 main_category，若为空则回退取 categories 并转为字符串。"""
    if isinstance(main_category, str) and main_category.strip():
        return " ".join(main_category.split())
    if isinstance(categories, list):
        parts = [" ".join(str(c).split()) for c in categories if c is not None and str(c).strip()]
        if parts:
            return " > ".join(parts)
    elif isinstance(categories, str) and categories.strip():
        return " ".join(categories.split())
    return ""


def flatten_text(val: Any) -> str:
    """将字符串或字符串列表拼接为单行干净文本。"""
    if isinstance(val, list):
        parts = [str(x).strip() for x in val if x is not None and str(x).strip()]
        text = " ".join(parts)
    elif isinstance(val, str):
        text = val.strip()
    else:
        text = ""
    return " ".join(text.split())


def parse_description(description: Any, features: Any, max_len: int = 300) -> str:
    """优先取 description，为空则取 features；拼接为字符串并截取前 300 个字符。"""
    text = flatten_text(description)
    if not text:
        text = flatten_text(features)
    return text[:max_len]


def extract_image_url(images: Any) -> str:
    """从 images 列表中提取第一张有效图片 URL（优先级：large > hi_res > thumb）。"""
    if not isinstance(images, list):
        return ""
    for img in images:
        if not isinstance(img, dict):
            continue
        for key in ("large", "hi_res", "thumb"):
            url = img.get(key)
            if isinstance(url, str):
                url_clean = url.strip()
                if url_clean.startswith("http"):
                    return url_clean
    return ""


def find_input_files(base_dir: Path) -> tuple[Path, Path]:
    """自动发现目录下的商品元数据文件与评分文件。"""
    meta_files = sorted(base_dir.glob("meta_*.jsonl.gz"))
    if not meta_files:
        raise FileNotFoundError(f"未在 {base_dir} 下找到 meta_*.jsonl.gz 文件")
    meta_path = meta_files[0]

    rating_candidates = [
        p
        for p in sorted(list(base_dir.glob("*.jsonl.gz")) + list(base_dir.glob("*.csv.gz")))
        if not p.name.startswith("meta_")
    ]
    if not rating_candidates:
        raise FileNotFoundError(f"未在 {base_dir} 下找到评分 .jsonl.gz 或 .csv.gz 文件")
    rating_path = rating_candidates[0]
    return meta_path, rating_path


def process_products(meta_path: Path, output_csv: Path) -> Set[str]:
    """流式读取商品元数据，清洗、过滤、按 item_id 去重并输出 clean_products.csv。"""
    print(f"[1/2] 正在流式处理商品元数据: {meta_path.name} -> {output_csv.name}")
    seen_items: Set[str] = set()
    total_raw = 0
    skipped_invalid = 0
    skipped_dup = 0

    fieldnames = [
        "item_id",
        "title",
        "price",
        "avg_rating",
        "rating_num",
        "category",
        "description",
        "image_url",
    ]

    with (
        gzip.open(meta_path, mode="rt", encoding="utf-8") as fin,
        open(output_csv, mode="w", encoding="utf-8", newline="") as fout,
    ):
        writer = csv.writer(fout)
        writer.writerow(fieldnames)

        for line in fin:
            line = line.strip()
            if not line:
                continue
            total_raw += 1
            record = json.loads(line)

            raw_id = record.get("parent_asin")
            item_id = str(raw_id).strip() if raw_id is not None else ""

            raw_title = record.get("title")
            title = " ".join(str(raw_title).split()) if raw_title is not None else ""

            image_url = extract_image_url(record.get("images"))

            # 过滤条件：非空 item_id、非空 title、以 http 开头的有效 image_url
            if not item_id or not title or not image_url.startswith("http"):
                skipped_invalid += 1
                continue

            # 按 item_id 去重
            if item_id in seen_items:
                skipped_dup += 1
                continue
            seen_items.add(item_id)

            price = parse_price(record.get("price"))
            avg_rating = parse_float(record.get("average_rating"))
            rating_num = parse_int(record.get("rating_number"))
            category = parse_category(record.get("main_category"), record.get("categories"))
            description = parse_description(record.get("description"), record.get("features"), max_len=300)

            writer.writerow([
                item_id,
                title,
                "" if price is None else price,
                "" if avg_rating is None else avg_rating,
                "" if rating_num is None else rating_num,
                category,
                description,
                image_url,
            ])

    print(
        f"      原始商品行数: {total_raw:,} | 丢弃无效(无标题/无图/无ID): {skipped_invalid:,} "
        f"| 去重丢弃: {skipped_dup:,} | 最终保留商品数: {len(seen_items):,}"
    )
    return seen_items


def iter_raw_ratings(rating_path: Path):
    """兼容流式读取 .jsonl.gz 与 .csv.gz 格式的评分压缩包。"""
    with gzip.open(rating_path, mode="rt", encoding="utf-8") as fin:
        if rating_path.name.endswith(".jsonl.gz"):
            for line in fin:
                line = line.strip()
                if not line:
                    continue
                d = json.loads(line)
                yield (
                    d.get("user_id"),
                    d.get("parent_asin") if d.get("parent_asin") is not None else d.get("item_id"),
                    d.get("rating"),
                    d.get("timestamp"),
                )
        else:
            reader = csv.DictReader(fin)
            for row in reader:
                yield (
                    row.get("user_id"),
                    row.get("parent_asin") or row.get("item_id") or row.get("asin"),
                    row.get("rating"),
                    row.get("timestamp"),
                )


def process_ratings(
    rating_path: Path,
    valid_items: Set[str],
    output_csv: Path,
    max_ratings: int = MAX_RATINGS,
) -> None:
    """流式读取评分文件，对齐有效商品，并在超限时优先保留活跃用户记录。"""
    print(f"[2/2] 正在流式处理用户评分: {rating_path.name} -> {output_csv.name}")
    total_raw = 0
    unaligned_or_invalid = 0
    aligned_rows = []

    for raw_uid, raw_iid, raw_rating, raw_ts in iter_raw_ratings(rating_path):
        total_raw += 1
        user_id = str(raw_uid).strip() if raw_uid is not None else ""
        item_id = str(raw_iid).strip() if raw_iid is not None else ""
        if not user_id or not item_id or item_id not in valid_items:
            unaligned_or_invalid += 1
            continue

        rating = parse_float(raw_rating)
        timestamp = parse_int(raw_ts)
        if rating is None or timestamp is None:
            unaligned_or_invalid += 1
            continue

        aligned_rows.append((user_id, item_id, rating, timestamp))

    df = pd.DataFrame(aligned_rows, columns=["user_id", "item_id", "rating", "timestamp"])
    aligned_count = len(df)

    # 同一用户对同一 parent_asin 的重复评价保留最新一条
    df = df.sort_values("timestamp", ascending=True).drop_duplicates(
        subset=["user_id", "item_id"], keep="last"
    )
    dedup_count = len(df)

    if len(df) > max_ratings:
        user_activity = df["user_id"].value_counts()
        df["_user_cnt"] = df["user_id"].map(user_activity)
        df = (
            df.sort_values(
                by=["_user_cnt", "user_id", "timestamp"],
                ascending=[False, True, False],
            )
            .head(max_ratings)
            .drop(columns=["_user_cnt"])
        )

    df.to_csv(output_csv, index=False, encoding="utf-8")
    print(
        f"      原始评分行数: {total_raw:,} | 未对齐或缺失字段丢弃: {unaligned_or_invalid:,} "
        f"| 对齐后行数: {aligned_count:,} | (user,item)去重后: {dedup_count:,} "
        f"| 最终输出行数: {len(df):,}"
    )


def print_summary(products_csv: Path, ratings_csv: Path) -> None:
    """读取生成的 CSV 文件并打印统计汇报。"""
    print("\n" + "=" * 70)
    print("数据清洗结果统计验证")
    print("=" * 70)

    products_df = pd.read_csv(products_csv)
    print(f"\n1. [{products_csv.name}]")
    print(f"   - 总商品数: {len(products_df):,}")
    print("   - 前 3 行数据:")
    print(products_df.head(3).to_string(index=False))

    ratings_df = pd.read_csv(ratings_csv)
    print(f"\n2. [{ratings_csv.name}]")
    print(f"   - 总评分数: {len(ratings_df):,}")
    print(f"   - 独立用户数 (Unique Users): {ratings_df['user_id'].nunique():,}")
    print(f"   - 独立商品数 (Unique Items): {ratings_df['item_id'].nunique():,}")
    print("   - 前 3 行数据:")
    print(ratings_df.head(3).to_string(index=False))


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    raw_dir = base_dir / "raw" if (base_dir / "raw").is_dir() else base_dir
    cleaned_dir = base_dir / "cleaned"
    cleaned_dir.mkdir(parents=True, exist_ok=True)

    meta_path, rating_path = find_input_files(raw_dir)

    products_csv = cleaned_dir / "clean_products.csv"
    ratings_csv = cleaned_dir / "clean_ratings.csv"

    valid_items = process_products(meta_path, products_csv)
    process_ratings(rating_path, valid_items, ratings_csv, max_ratings=MAX_RATINGS)
    print_summary(products_csv, ratings_csv)


if __name__ == "__main__":
    main()
