"""客户表 — 已迁移到 PostgreSQL Olist schema"""
from app.models.database import Base

class Customer(Base):
    __tablename__ = "customers"
    __table_args__ = {"extend_existing": True}
    pass
