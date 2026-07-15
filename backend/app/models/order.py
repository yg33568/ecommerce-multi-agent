"""
订单表 — 已迁移到 PostgreSQL Olist schema
此文件不再使用，保留仅为避免导入错误
"""
from app.models.database import Base

class Order(Base):
    __tablename__ = "orders"
    __table_args__ = {"extend_existing": True}
    # 列定义由 schema.sql / PostgreSQL 管理
    pass
