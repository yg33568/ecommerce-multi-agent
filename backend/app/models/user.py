"""
用户表 ORM 模型
"""

from datetime import datetime
from sqlalchemy import String, DateTime, Integer, Boolean, func, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


class User(Base):
    __tablename__ = "users"

    user_id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    email: Mapped[str | None] = mapped_column(String(200))
    role_id: Mapped[int] = mapped_column(Integer, ForeignKey("roles.role_id"), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    last_login: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    role = relationship("Role", lazy="selectin")

    @property
    def id(self):
        return self.user_id

    @property
    def role_name(self):
        return self.role.role_name if self.role else "VISITOR"

    def __repr__(self):
        return f"<User(id={self.user_id}, username='{self.username}', role='{self.role_name}')>"
