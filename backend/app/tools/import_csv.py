"""
CSV 数据导入工具
支持 Kaggle Olist 等电商数据集批量导入

用法:
    python -m app.tools.import_csv <csv_path> --table <table_name> [--limit N] [--skip N]

示例:
    python -m app.tools.import_csv data/olist_products.csv --table products
    python -m app.tools.import_csv data/olist_orders.csv   --table orders   --limit 1000
"""

import asyncio
import argparse
import sys
from pathlib import Path

import pandas as pd
from loguru import logger

# 确保 backend 在 path 中
sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))

from app.models.database import get_sessionmaker, init_db, close_db
from app.models.user import User
# Product/Customer/Order 已迁移到 PostgreSQL Olist schema, 不再通过 ORM 管理
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert


# ──────────────────────────────────────────────
# 表注册表：table_name -> ORM 模型
# ──────────────────────────────────────────────

TABLE_REGISTRY = {
    "users": User,
}


# ──────────────────────────────────────────────
# 默认列映射：CSV 列名 -> ORM 字段名
# Kaggle Olist 数据集常用列名适配
# ──────────────────────────────────────────────

DEFAULT_COLUMN_MAP = {
    # --- Products ---
    "product_id": "id",
    "product_category_name": "category",
    "product_name_lenght": None,  # 跳过
    "product_description_lenght": None,
    "product_photos_qty": None,
    "product_weight_g": None,
    "product_length_cm": None,
    "product_height_cm": None,
    "product_width_cm": None,
    # --- Orders / Order Items ---
    "order_id": "id",
    "order_item_id": None,
    "order_status": None,
    "order_purchase_timestamp": "order_date",
    "order_approved_at": None,
    "order_delivered_carrier_date": None,
    "order_delivered_customer_date": None,
    "order_estimated_delivery_date": None,
    "payment_sequential": None,
    "payment_type": None,
    "payment_installments": None,
    "payment_value": None,
    "freight_value": None,
    "shipping_limit_date": None,
    "seller_id": None,
    # --- Customers ---
    "customer_id": "id",
    "customer_unique_id": None,
    "customer_zip_code_prefix": "city",  # 近似映射
    "customer_city": "city",
    "customer_state": None,
    # --- Reviews ---
    "review_id": None,
    "review_score": None,
    "review_comment_title": None,
    "review_comment_message": None,
    "review_creation_date": None,
    "review_answer_timestamp": None,
}


def _normalize_col(col: str) -> str:
    """统一列名格式: 小写 + 去空格"""
    return col.strip().lower().replace(" ", "_")


def _map_columns(df: pd.DataFrame, table: str) -> pd.DataFrame:
    """将 CSV 列名映射到 ORM 字段名，并删除映射为 None 的无用列"""
    # 先标准化
    df.columns = [_normalize_col(c) for c in df.columns]

    # 应用映射
    rename = {}
    drop = []
    for col in df.columns:
        if col in DEFAULT_COLUMN_MAP:
            target = DEFAULT_COLUMN_MAP[col]
            if target is None:
                drop.append(col)
            else:
                rename[col] = target

    df = df.drop(columns=[c for c in drop if c in df.columns], errors="ignore")
    df = df.rename(columns=rename)
    return df


def _convert_dates(df: pd.DataFrame) -> pd.DataFrame:
    """将常见的日期列转为 date 类型"""
    date_cols = ["order_date", "created_at", "updated_at"]
    for col in date_cols:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], errors="coerce").dt.date
    return df


async def import_csv(
    csv_path: str,
    table: str,
    limit: int | None = None,
    skip: int = 0,
    column_map: dict[str, str] | None = None,
):
    """
    将 CSV 文件导入指定数据库表

    Args:
        csv_path:  CSV 文件路径
        table:     目标表名 (users/products/customers/orders)
        limit:     最多导入行数
        skip:      跳过前 N 行
        column_map:自定义列映射 {csv_col: orm_field}
    """
    if table not in TABLE_REGISTRY:
        raise ValueError(f"Unknown table '{table}'. Available: {list(TABLE_REGISTRY)}")

    model = TABLE_REGISTRY[table]

    # ── 读取 CSV ──
    logger.info(f"Reading: {csv_path}")
    df = pd.read_csv(csv_path)

    if skip:
        df = df.iloc[skip:]
    if limit:
        df = df.head(limit)

    logger.info(f"  {len(df)} rows loaded")

    # ── 列映射 ──
    df = _map_columns(df, table)
    df = _convert_dates(df)

    # 只保留 ORM 模型中存在的字段
    orm_fields = {c.name for c in model.__table__.columns}
    keep_cols = [c for c in df.columns if c in orm_fields]
    df = df[keep_cols]
    logger.info(f"  Mapped columns: {keep_cols}")

    # ── 写入数据库 ──
    await init_db()
    sessionmaker = get_sessionmaker()

    rows = df.to_dict(orient="records")
    if not rows:
        logger.warning("  No rows to insert.")
        return 0

    batch_size = 500
    inserted = 0

    async with sessionmaker() as session:
        for i in range(0, len(rows), batch_size):
            batch = rows[i : i + batch_size]
            stmt = sqlite_insert(model).values(batch)

            # 冲突时忽略（基于主键）
            stmt = stmt.on_conflict_do_nothing()

            await session.execute(stmt)
            await session.commit()
            inserted += len(batch)
        logger.info(f"  Inserted: {inserted} rows into '{table}'")

    await close_db()
    return inserted


# ──────────────────────────────────────────────
# CLI
# ──────────────────────────────────────────────

async def _main():
    parser = argparse.ArgumentParser(description="Import CSV data into database.")
    parser.add_argument("csv", help="Path to CSV file")
    parser.add_argument("--table", "-t", required=True, choices=list(TABLE_REGISTRY), help="Target table")
    parser.add_argument("--limit", "-l", type=int, default=None, help="Max rows to import")
    parser.add_argument("--skip", "-s", type=int, default=0, help="Skip first N rows")
    args = parser.parse_args()

    await import_csv(args.csv, args.table, limit=args.limit, skip=args.skip)


if __name__ == "__main__":
    asyncio.run(_main())
