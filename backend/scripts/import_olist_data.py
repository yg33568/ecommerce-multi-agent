#!/usr/bin/env python
"""
Olist 巴西电商数据集导入工具

功能:
- 读取 backend/data/kaggle_data/olist/*.csv
- 自动建表 (执行 database/schema.sql)
- 按 FK 顺序逐表导入 PostgreSQL
- 显示进度 + 生成导入日志

用法:
    cd backend
    python scripts/import_olist_data.py

前提:
    - .env 中 DATABASE_URL 指向 PostgreSQL
    - 已通过 download_dataset.bat 下载好 CSV 文件
"""

import os
import sys
import time
from datetime import datetime
from pathlib import Path

import pandas as pd
from dotenv import load_dotenv
from loguru import logger
from sqlalchemy import create_engine, text

# ── 项目根目录 ──
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
BACKEND_DIR = Path(__file__).resolve().parent.parent

# ── 日志 ──
LOG_DIR = BACKEND_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)
LOG_FILE = LOG_DIR / f"import_olist_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"

logger.remove()
logger.add(sys.stdout, level="INFO", format="<green>{time:HH:mm:ss}</green> | <level>{message}</level>")
logger.add(LOG_FILE, level="DEBUG", format="{time:YYYY-MM-DD HH:mm:ss.SSS} | {level:8} | {message}")

# ── 加载 .env ──
env_path = BACKEND_DIR / ".env"
if env_path.exists():
    load_dotenv(env_path)
    logger.info(f"Loaded .env from {env_path}")
else:
    logger.warning(f".env not found at {env_path}, using system env")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://postgres:password@localhost:5432/ecommerce_agent")
SCHEMA_SQL = PROJECT_ROOT / "database" / "schema.sql"
CSV_DIR = BACKEND_DIR / "data" / "kaggle_data" / "olist"

# ═══════════════════════════════════════════════════════════
# 导入配置: (CSV文件名, 表名, 列映射, 主键)
# ═══════════════════════════════════════════════════════════

IMPORT_ORDER = [
    {
        "csv": "olist_customers_dataset.csv",
        "table": "customers",
        "columns": {
            "customer_id": "customer_id",
            "customer_unique_id": "customer_unique_id",
            "customer_zip_code_prefix": "customer_zip_code_prefix",
            "customer_city": "customer_city",
            "customer_state": "customer_state",
        },
        "pk": "customer_id",
    },
    {
        "csv": "olist_products_dataset.csv",
        "table": "products",
        "columns": {
            "product_id": "product_id",
            "product_category_name": "product_category_name",
            "product_weight_g": "product_weight_g",
            "product_length_cm": "product_length_cm",
            "product_height_cm": "product_height_cm",
            "product_width_cm": "product_width_cm",
        },
        "pk": "product_id",
    },
    {
        "csv": "olist_sellers_dataset.csv",
        "table": "sellers",
        "columns": {
            "seller_id": "seller_id",
            "seller_zip_code_prefix": "seller_zip_code_prefix",
            "seller_city": "seller_city",
            "seller_state": "seller_state",
        },
        "pk": "seller_id",
    },
    {
        "csv": "olist_orders_dataset.csv",
        "table": "orders",
        "columns": {
            "order_id": "order_id",
            "customer_id": "customer_id",
            "order_status": "order_status",
            "order_purchase_timestamp": "order_purchase_timestamp",
            "order_approved_at": "order_approved_at",
            "order_delivered_carrier_date": "order_delivered_carrier_date",
            "order_delivered_customer_date": "order_delivered_customer_date",
            "order_estimated_delivery_date": "order_estimated_delivery_date",
        },
        "pk": "order_id",
        "datetime_cols": [
            "order_purchase_timestamp", "order_approved_at",
            "order_delivered_carrier_date", "order_delivered_customer_date",
            "order_estimated_delivery_date",
        ],
    },
    {
        "csv": "olist_order_items_dataset.csv",
        "table": "order_items",
        "columns": {
            "order_id": "order_id",
            "order_item_id": "order_item_id",
            "product_id": "product_id",
            "seller_id": "seller_id",
            "shipping_limit_date": "shipping_limit_date",
            "price": "price",
            "freight_value": "freight_value",
        },
        "pk": None,  # composite PK: order_id + order_item_id
        "datetime_cols": ["shipping_limit_date"],
        "composite_pk": ["order_id", "order_item_id"],
    },
    {
        "csv": "olist_order_payments_dataset.csv",
        "table": "payments",
        "columns": {
            "order_id": "order_id",
            "payment_sequential": "payment_sequential",
            "payment_type": "payment_type",
            "payment_installments": "payment_installments",
            "payment_value": "payment_value",
        },
        "pk": None,
        "skip_create": True,  # SERIAL PK 自动生成, 表已建
    },
    {
        "csv": "olist_order_reviews_dataset.csv",
        "table": "reviews",
        "columns": {
            "review_id": "review_id",
            "order_id": "order_id",
            "review_score": "review_score",
            "review_comment_title": "review_comment_title",
            "review_comment_message": "review_comment_message",
            "review_creation_date": "review_creation_date",
            "review_answer_timestamp": "review_answer_timestamp",
        },
        "pk": "review_id",
        "datetime_cols": ["review_creation_date", "review_answer_timestamp"],
    },
    {
        "csv": "olist_geolocation_dataset.csv",
        "table": "geolocation",
        "columns": {
            "geolocation_zip_code_prefix": "geolocation_zip_code_prefix",
            "geolocation_lat": "geolocation_lat",
            "geolocation_lng": "geolocation_lng",
            "geolocation_city": "geolocation_city",
            "geolocation_state": "geolocation_state",
        },
        "pk": None,
        "skip_create": True,
        "sample": 50000,  # geolocation 有 100 万行, 默认只导入 5 万
    },
]

# ═══════════════════════════════════════════════════════════
# Import Engine
# ═══════════════════════════════════════════════════════════

class OlistImporter:
    def __init__(self):
        self.engine = create_engine(
            DATABASE_URL.replace("+asyncpg", "+psycopg2").replace("+aiosqlite", "+pysqlite"),
            echo=False,
        )
        self.stats = {"total": 0, "success": 0, "fail": 0, "skipped": 0}
        self.start_time = None

    # ── 入口 ──
    def run(self):
        self.start_time = time.time()
        logger.info("=" * 60)
        logger.info("Olist 数据集导入开始")
        logger.info(f"数据库: {DATABASE_URL.split('@')[-1] if '@' in DATABASE_URL else DATABASE_URL}")
        logger.info(f"CSV目录: {CSV_DIR}")
        logger.info("=" * 60)

        # 1. 建表
        self._create_tables()

        # 2. 逐表导入
        for idx, config in enumerate(IMPORT_ORDER, 1):
            self._import_one(idx, config)

        # 3. 汇总
        elapsed = time.time() - self.start_time
        logger.info("=" * 60)
        logger.info(f"导入完成! 耗时: {elapsed:.1f}s | "
                    f"成功: {self.stats['success']} | "
                    f"失败: {self.stats['fail']} | "
                    f"跳过: {self.stats['skipped']}")
        logger.info(f"日志文件: {LOG_FILE}")
        logger.info("=" * 60)

    # ── 建表 ──
    def _create_tables(self):
        """执行 schema.sql 建业务表 + 系统表 (IF NOT EXISTS)"""
        if not SCHEMA_SQL.exists():
            logger.warning(f"schema.sql 不存在: {SCHEMA_SQL}, 将依靠 pandas to_sql 自动建表")
            return

        logger.info(f"[DDL] 执行 schema.sql ...")
        sql_content = SCHEMA_SQL.read_text(encoding="utf-8")

        # 只执行业务表的 CREATE TABLE (排除系统表和 INSERT 种子数据)
        statements = []
        in_business = False
        for line in sql_content.split("\n"):
            if "1. 业务表" in line:
                in_business = True
                continue
            if "2. 系统管理表" in line:
                in_business = False
                continue
            if not in_business:
                continue
            statements.append(line)

        ddl = "\n".join(statements)

        # 提取每个 CREATE TABLE (到分号结束)
        import re
        creates = re.findall(r'CREATE TABLE.*?;', ddl, re.DOTALL)

        with self.engine.connect() as conn:
            for stmt in creates:
                try:
                    # 用 IF NOT EXISTS 包裹
                    stmt = stmt.strip().rstrip(";")
                    # 把 CREATE TABLE xxx 改成 CREATE TABLE IF NOT EXISTS xxx
                    stmt = stmt.replace("CREATE TABLE ", "CREATE TABLE IF NOT EXISTS ")
                    conn.execute(text(stmt))
                    conn.commit()
                except Exception as e:
                    logger.error(f"  DDL 失败: {str(e)[:100]}")

        logger.info(f"  [OK] {len(creates)} 张业务表已就绪")

    # ── 单表导入 ──
    def _import_one(self, idx: int, config: dict):
        csv_name = config["csv"]
        table    = config["table"]
        csv_path = CSV_DIR / csv_name

        logger.info(f"[{idx}/{len(IMPORT_ORDER)}] {table} <- {csv_name}")

        # 检查文件
        if not csv_path.exists():
            logger.warning(f"  [SKIP] 文件不存在: {csv_path}")
            self.stats["skipped"] += 1
            return

        # 检查 sample 限制
        sample_n = config.get("sample")
        row_label = f"(前 {sample_n} 行)" if sample_n else "(全部)"

        try:
            # 读取 CSV
            t0 = time.time()
            nrows = sample_n if sample_n else None
            df = pd.read_csv(csv_path, nrows=nrows)
            read_time = time.time() - t0

            row_count = len(df)
            logger.info(f"  读取: {row_count} 行 {row_label} ({read_time:.1f}s)")

            # 列映射 & 重命名
            col_map = config.get("columns", {})
            df = df[list(col_map.keys())].rename(columns=col_map)

            # 处理日期列
            for col in config.get("datetime_cols", []):
                if col in df.columns:
                    df[col] = pd.to_datetime(df[col], errors="coerce")

            # 去重 (按主键)
            pk = config.get("pk")
            if pk and pk in df.columns:
                before = len(df)
                df = df.drop_duplicates(subset=[pk], keep="first")
                if len(df) < before:
                    logger.info(f"  去重: {before} -> {len(df)}")

            # 写入 PostgreSQL
            t1 = time.time()
            df.to_sql(
                name=table,
                con=self.engine,
                if_exists="append",
                index=False,
                method="multi",
                chunksize=5000,
            )
            write_time = time.time() - t1

            logger.info(f"  [OK] 写入 {len(df)} 行 ({write_time:.1f}s)")
            self.stats["success"] += 1
            self.stats["total"] += len(df)

        except Exception as e:
            logger.error(f"  [FAIL] {table}: {str(e)[:120]}")
            self.stats["fail"] += 1


# ═══════════════════════════════════════════════════════════
# Main
# ═══════════════════════════════════════════════════════════

if __name__ == "__main__":
    importer = OlistImporter()
    importer.run()
