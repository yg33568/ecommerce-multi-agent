#!/usr/bin/env python
"""
Olist 数据清洗模块

功能:
- 读取原始 CSV → 清洗 → 输出到 clean_data/
- 处理: 空值填充、重复去重、日期规范化、字段统一
- 异常检测: 负价格、日期倒挂、金额异常
- 生成 data_quality_report.md

用法:
    cd backend
    python scripts/clean_olist_data.py

原始数据: backend/data/kaggle_data/olist/*.csv  (只读, 不做修改)
清洗输出: backend/data/clean_data/clean_*.csv
质量报告: docs/data_quality_report.md
"""

import sys
import re
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import numpy as np
from loguru import logger

# ── 路径 ──
BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent
RAW_DIR    = BACKEND_DIR / "data" / "kaggle_data" / "olist"
CLEAN_DIR  = BACKEND_DIR / "data" / "clean_data"
REPORT_PATH = PROJECT_ROOT / "docs" / "data_quality_report.md"

CLEAN_DIR.mkdir(parents=True, exist_ok=True)

# ── 日志 ──
logger.remove()
logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{message}</level>")

# ═══════════════════════════════════════════════════════════
# Quality Report 数据收集
# ═══════════════════════════════════════════════════════════

report_lines: list[str] = []
report_stats: dict[str, dict] = {}

def report_append(line: str):
    report_lines.append(line)

def report_header(title: str, level: int = 1):
    prefix = "#" * level
    report_append(f"\n{prefix} {title}\n")

def report_table(headers: list[str], rows: list[list]):
    report_append("| " + " | ".join(headers) + " |")
    report_append("| " + " | ".join(["---"] * len(headers)) + " |")
    for row in rows:
        report_append("| " + " | ".join(str(v) for v in row) + " |")

# ═══════════════════════════════════════════════════════════
# 通用清洗函数
# ═══════════════════════════════════════════════════════════

def load_csv(filename: str) -> pd.DataFrame:
    """读取原始 CSV"""
    path = RAW_DIR / filename
    if not path.exists():
        logger.warning(f"文件不存在: {path}")
        return pd.DataFrame()
    return pd.read_csv(path)

def save_clean(df: pd.DataFrame, filename: str):
    """保存清洗后的 CSV"""
    path = CLEAN_DIR / f"clean_{filename}"
    df.to_csv(path, index=False, encoding="utf-8")
    logger.info(f"  保存: {path} ({len(df)} rows)")

def drop_duplicates_by_pk(df: pd.DataFrame, pk: str | list[str]) -> tuple[pd.DataFrame, int]:
    """按主键去重, 保留第一条, 返回去重后的 df 和去重数"""
    before = len(df)
    pk_list = [pk] if isinstance(pk, str) else pk
    existing = [c for c in pk_list if c in df.columns]
    if existing:
        df = df.drop_duplicates(subset=existing, keep="first")
    return df, before - len(df)

def normalize_dates(df: pd.DataFrame, cols: list[str]) -> tuple[pd.DataFrame, int]:
    """统一日期格式为 YYYY-MM-DD HH:MM:SS, 返回修复数"""
    fixed = 0
    for col in cols:
        if col in df.columns:
            before_nat = df[col].isna().sum()
            df[col] = pd.to_datetime(df[col], errors="coerce")
            after_nat = df[col].isna().sum()
            fixed += (after_nat - before_nat)
    return df, fixed

def fill_nulls_smart(df: pd.DataFrame, config: dict[str, Any]) -> pd.DataFrame:
    """智能填充空值: 数字→0, 文本→'unknown', 日期→NaT"""
    for col, fill_val in config.items():
        if col in df.columns:
            df[col] = df[col].fillna(fill_val)
    return df

# ═══════════════════════════════════════════════════════════
# 逐表清洗
# ═══════════════════════════════════════════════════════════

def clean_customers(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 customers"""
    logger.info("清洗 customers...")
    before = len(raw)
    stats = {"raw_count": before, "table": "customers"}

    # 去重
    raw, dup_count = drop_duplicates_by_pk(raw, "customer_id")

    # 空值
    null_count = raw.isnull().sum().sum()
    raw = fill_nulls_smart(raw, {
        "customer_zip_code_prefix": "00000",
        "customer_city": "unknown",
        "customer_state": "UN",
    })

    # 统一字段: 大写 state
    if "customer_state" in raw.columns:
        raw["customer_state"] = raw["customer_state"].str.upper().str.strip()

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": null_count, "anomalies": 0,
    })
    report_stats["customers"] = stats
    return raw


def clean_orders(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 orders — 重点: 日期校验"""
    logger.info("清洗 orders...")
    before = len(raw)
    stats = {"raw_count": before, "table": "orders"}

    raw, dup_count = drop_duplicates_by_pk(raw, "order_id")

    # 日期列
    date_cols = [c for c in ["order_purchase_timestamp", "order_approved_at",
                 "order_delivered_carrier_date", "order_delivered_customer_date",
                 "order_estimated_delivery_date"] if c in raw.columns]

    null_before = raw[date_cols].isnull().sum().sum()
    raw, date_bad = normalize_dates(raw, date_cols)

    # 异常: 已发货但没有发货日期
    anomaly_count = 0
    if "order_status" in raw.columns and "order_delivered_customer_date" in raw.columns:
        delivered_no_date = raw[
            (raw["order_status"] == "delivered") &
            (raw["order_delivered_customer_date"].isna())
        ]
        anomaly_count += len(delivered_no_date)
        if len(delivered_no_date) > 0:
            logger.warning(f"  异常: {len(delivered_no_date)} 笔已发货但无签收日期")

    # 异常: 签收日期早于下单日期
    if "order_purchase_timestamp" in raw.columns and "order_delivered_customer_date" in raw.columns:
        mask = (raw["order_delivered_customer_date"].notna() &
                raw["order_purchase_timestamp"].notna() &
                (raw["order_delivered_customer_date"] < raw["order_purchase_timestamp"]))
        anomaly_count += mask.sum()
        if mask.sum() > 0:
            logger.warning(f"  异常: {mask.sum()} 笔签收日期早于下单日期, 置为 NaT")
            raw.loc[mask, "order_delivered_customer_date"] = pd.NaT

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": int(null_before), "anomalies": anomaly_count,
    })
    report_stats["orders"] = stats
    return raw


def clean_products(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 products — 检查负值"""
    logger.info("清洗 products...")
    before = len(raw)
    stats = {"raw_count": before, "table": "products"}

    raw, dup_count = drop_duplicates_by_pk(raw, "product_id")

    # 空值
    null_count = raw.isnull().sum().sum()
    raw = fill_nulls_smart(raw, {
        "product_category_name": "unknown",
        "product_weight_g": 0, "product_length_cm": 0,
        "product_height_cm": 0, "product_width_cm": 0,
    })

    # 异常: 尺寸/重量为 0 或负数
    anomaly_count = 0
    for col in ["product_weight_g", "product_length_cm", "product_height_cm", "product_width_cm"]:
        if col in raw.columns:
            neg = (raw[col] < 0).sum()
            if neg > 0:
                logger.warning(f"  {col}: {neg} 个负值, 置为 0")
                raw.loc[raw[col] < 0, col] = 0
                anomaly_count += neg

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": int(null_count), "anomalies": anomaly_count,
    })
    report_stats["products"] = stats
    return raw


def clean_sellers(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 sellers"""
    logger.info("清洗 sellers...")
    before = len(raw)
    stats = {"raw_count": before, "table": "sellers"}

    raw, dup_count = drop_duplicates_by_pk(raw, "seller_id")

    null_count = raw.isnull().sum().sum()
    raw = fill_nulls_smart(raw, {
        "seller_zip_code_prefix": "00000",
        "seller_city": "unknown",
        "seller_state": "UN",
    })
    if "seller_state" in raw.columns:
        raw["seller_state"] = raw["seller_state"].str.upper().str.strip()

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": int(null_count), "anomalies": 0,
    })
    report_stats["sellers"] = stats
    return raw


def clean_order_items(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 order_items — 重点: 价格和运费异常"""
    logger.info("清洗 order_items...")
    before = len(raw)
    stats = {"raw_count": before, "table": "order_items"}

    raw, dup_count = drop_duplicates_by_pk(raw, ["order_id", "order_item_id"])

    null_count = raw.isnull().sum().sum()
    raw, date_bad = normalize_dates(raw, ["shipping_limit_date"])

    # 异常: price <= 0
    anomaly_count = 0
    if "price" in raw.columns:
        neg_price = (raw["price"] <= 0).sum()
        if neg_price > 0:
            logger.warning(f"  price<=0: {neg_price} 条, 删除")
            raw = raw[raw["price"] > 0]
            anomaly_count += neg_price

    # 异常: freight_value < 0
    if "freight_value" in raw.columns:
        neg_freight = (raw["freight_value"] < 0).sum()
        if neg_freight > 0:
            logger.warning(f"  freight_value<0: {neg_freight} 条, 置为 0")
            raw.loc[raw["freight_value"] < 0, "freight_value"] = 0
            anomaly_count += neg_freight

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": int(null_count), "anomalies": anomaly_count,
    })
    report_stats["order_items"] = stats
    return raw


def clean_payments(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 payments — 检查金额异常"""
    logger.info("清洗 payments...")
    before = len(raw)
    stats = {"raw_count": before, "table": "payments"}

    null_count = raw.isnull().sum().sum()

    # 异常: payment_value <= 0
    anomaly_count = 0
    if "payment_value" in raw.columns:
        anomaly_count = (raw["payment_value"] <= 0).sum()
        if anomaly_count > 0:
            logger.warning(f"  payment_value<=0: {anomaly_count} 条, 删除")
            raw = raw[raw["payment_value"] > 0]

    # 异常: payment_installments 不合理
    if "payment_installments" in raw.columns:
        bad_install = (raw["payment_installments"] <= 0).sum()
        if bad_install > 0:
            raw.loc[raw["payment_installments"] <= 0, "payment_installments"] = 1
            anomaly_count += bad_install

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": 0,
        "nulls_filled": int(null_count), "anomalies": anomaly_count,
    })
    report_stats["payments"] = stats
    return raw


def clean_reviews(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 reviews"""
    logger.info("清洗 reviews...")
    before = len(raw)
    stats = {"raw_count": before, "table": "reviews"}

    raw, dup_count = drop_duplicates_by_pk(raw, "review_id")

    null_count = raw.isnull().sum().sum()
    raw = fill_nulls_smart(raw, {
        "review_comment_title": "",
        "review_comment_message": "",
    })
    raw, date_bad = normalize_dates(raw, ["review_creation_date", "review_answer_timestamp"])

    # 异常: score 超出 1-5
    anomaly_count = 0
    if "review_score" in raw.columns:
        bad_score = (~raw["review_score"].between(1, 5)).sum()
        if bad_score > 0:
            logger.warning(f"  review_score 超出 1-5: {bad_score} 条, 删除")
            raw = raw[raw["review_score"].between(1, 5)]
            anomaly_count += bad_score

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": int(null_count), "anomalies": anomaly_count,
    })
    report_stats["reviews"] = stats
    return raw


def clean_geolocation(raw: pd.DataFrame) -> pd.DataFrame:
    """清洗 geolocation — 大表, 抽样去重"""
    logger.info("清洗 geolocation (100万行, 可能较慢)...")
    before = len(raw)
    stats = {"raw_count": before, "table": "geolocation"}

    raw, dup_count = drop_duplicates_by_pk(raw, ["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"])

    null_count = raw.isnull().sum().sum()
    raw = fill_nulls_smart(raw, {
        "geolocation_city": "unknown",
        "geolocation_state": "UN",
    })
    if "geolocation_state" in raw.columns:
        raw["geolocation_state"] = raw["geolocation_state"].str.upper().str.strip()

    after = len(raw)
    stats.update({
        "clean_count": after, "duplicates_removed": dup_count,
        "nulls_filled": int(null_count), "anomalies": 0,
    })
    report_stats["geolocation"] = stats
    return raw

# ═══════════════════════════════════════════════════════════
# 质量报告生成
# ═══════════════════════════════════════════════════════════

def generate_report():
    """生成 Markdown 格式的数据质量报告"""
    report_header("Olist 数据质量报告", 1)
    report_append(f"**生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
    report_append(f"**原始数据**: `backend/data/kaggle_data/olist/`\n")
    report_append(f"**清洗输出**: `backend/data/clean_data/clean_*.csv`\n")

    # ── 总览 ──
    report_header("数据总览", 2)
    overview_rows = []
    total_raw = 0
    total_clean = 0
    for name, st in report_stats.items():
        total_raw += st.get("raw_count", 0)
        total_clean += st.get("clean_count", 0)
        miss_pct = round((st["raw_count"] - st["clean_count"]) / max(st["raw_count"], 1) * 100, 2)
        overview_rows.append([
            name, f'{st["raw_count"]:,}', f'{st["clean_count"]:,}',
            f'{st["duplicates_removed"]:,}', f'{st.get("nulls_filled", 0):,}',
            f'{st.get("anomalies", 0):,}', f'{miss_pct}%',
        ])
    report_table(
        ["表名", "原始行数", "清洗后行数", "去重", "补空值", "异常数", "丢失率"],
        overview_rows,
    )
    report_append(f"\n**总计**: {total_raw:,} → {total_clean:,} 行 (清洗率 {(1-total_clean/max(total_raw,1))*100:.2f}%)\n")

    # ── 缺失分析 ──
    report_header("缺失值分析", 2)
    for name in ["customers", "orders", "products", "sellers", "order_items", "payments", "reviews", "geolocation"]:
        st = report_stats.get(name, {})
        report_append(f"- **{name}**: 空值填充 {st.get('nulls_filled', 0):,} 个")

    # ── 异常详情 ──
    report_header("异常数据详情", 2)
    anomaly_details = {
        "orders": "- 签收日期早于下单日期的异常订单已标记\n- 已发货但无签收日期的订单已记录",
        "order_items": "- price ≤ 0 的行已删除\n- freight_value < 0 的已置为 0",
        "payments": "- payment_value ≤ 0 的行已删除\n- payment_installments ≤ 0 的已置为 1",
        "products": "- 尺寸/重量为负数的已置为 0",
        "reviews": "- review_score 不在 1-5 范围的已删除",
    }
    for name, detail in anomaly_details.items():
        st = report_stats.get(name, {})
        if st.get("anomalies", 0) > 0:
            report_append(f"**{name}** ({st['anomalies']} 条异常):")
            report_append(detail)

    # ── 清洗规则 ──
    report_header("清洗规则说明", 2)
    report_append("""
| 规则 | 处理方式 |
|------|----------|
| 主键重复 | 保留第一条, 删除后续重复 |
| 文本空值 (city/state/category) | 填充 "unknown" |
| 数字空值 (weight/price) | 填充 0 |
| 日期空值 | 保留 NaT (不填充) |
| 日期格式不统一 | 统一转为 `YYYY-MM-DD HH:MM:SS` |
| price / payment_value ≤ 0 | 删除该行 |
| freight_value < 0 | 置为 0 |
| review_score 不在 1-5 | 删除该行 |
| state 字段 | 统一大写去空格 |
""")

    # ── 写入文件 ──
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text("\n".join(report_lines), encoding="utf-8")
    logger.info(f"质量报告: {REPORT_PATH}")

# ═══════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════

CLEANERS = [
    ("olist_customers_dataset.csv",     "customers.csv",     clean_customers),
    ("olist_orders_dataset.csv",        "orders.csv",        clean_orders),
    ("olist_products_dataset.csv",      "products.csv",      clean_products),
    ("olist_sellers_dataset.csv",       "sellers.csv",       clean_sellers),
    ("olist_order_items_dataset.csv",   "order_items.csv",   clean_order_items),
    ("olist_order_payments_dataset.csv","payments.csv",      clean_payments),
    ("olist_order_reviews_dataset.csv", "reviews.csv",       clean_reviews),
    ("olist_geolocation_dataset.csv",   "geolocation.csv",   clean_geolocation),
]

def main():
    logger.info("=" * 60)
    logger.info("Olist 数据清洗开始")
    logger.info(f"原始目录: {RAW_DIR}")
    logger.info(f"输出目录: {CLEAN_DIR}")
    logger.info(f"报告路径: {REPORT_PATH}")
    logger.info("=" * 60)

    for raw_file, clean_file, cleaner_fn in CLEANERS:
        logger.info(f"\n{'─'*40}")
        raw_df = load_csv(raw_file)
        if raw_df.empty:
            logger.warning(f"跳过: {raw_file} (文件不存在)")
            continue

        cleaned_df = cleaner_fn(raw_df)
        save_clean(cleaned_df, clean_file)

    logger.info(f"\n{'='*60}")
    generate_report()
    logger.info("数据清洗完成!")

if __name__ == "__main__":
    main()
