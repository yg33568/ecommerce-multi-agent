"""商品表 — 已迁移到 PostgreSQL Olist schema"""
from app.models.database import Base

class Product(Base):
    __tablename__ = "products"
    __table_args__ = {"extend_existing": True}
    pass
