"""
数据库连接管理
支持 SQLite (开发) / PostgreSQL (生产)，通过 DATABASE_URL 自动切换
"""

import os
from pathlib import Path
from urllib.parse import urlparse

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from loguru import logger

from app.config import get_settings

settings = get_settings()

# ──────────────────────────────────────────────
# Engine & Session
# ──────────────────────────────────────────────

_engine = None
_sessionmaker = None


def _resolve_sqlite_path(db_url: str) -> str:
    """确保 SQLite 文件的父目录存在"""
    parsed = urlparse(db_url)
    # urlparse 对 sqlite:// 的 path 是 "/./data/db.db" 这样的
    path = parsed.path.lstrip("/")
    # 处理 Windows 盘符
    if not Path(path).drive:
        # 相对于 backend/ 目录
        backend_dir = Path(__file__).resolve().parent.parent
        path = str(backend_dir / path)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # 重新组装 URL
    return f"sqlite+aiosqlite:///{path}"


def _create_engine():
    """根据 DATABASE_URL 创建异步引擎"""
    db_url = settings.DATABASE_URL
    connect_args = {}

    if settings.is_sqlite:
        db_url = _resolve_sqlite_path(db_url)
        connect_args["check_same_thread"] = False

    engine = create_async_engine(
        db_url,
        echo=settings.DEBUG,
        connect_args=connect_args,
    )
    return engine


def get_engine():
    global _engine
    if _engine is None:
        _engine = _create_engine()
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(
            get_engine(),
            class_=AsyncSession,
            expire_on_commit=False,
        )
    return _sessionmaker


async def get_session() -> AsyncSession:
    """FastAPI 依赖注入 - 获取数据库会话"""
    async with get_sessionmaker()() as session:
        try:
            yield session
        finally:
            await session.close()


# ──────────────────────────────────────────────
# 声明基类
# ──────────────────────────────────────────────

class Base(DeclarativeBase):
    """所有 ORM 模型的基类"""
    pass


# ──────────────────────────────────────────────
# 初始化
# ──────────────────────────────────────────────

async def init_db():
    """创建系统表（users）— 业务表由 schema.sql 管理"""
    import app.models.user     # noqa: F401
    import app.models.role     # noqa: F401

    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    logger.info(f"Database tables created ({settings.DATABASE_URL})")


async def drop_db():
    """删除所有表（危险操作）"""
    engine = get_engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    logger.warning("Database tables dropped")


async def close_db():
    """关闭数据库连接"""
    global _engine, _sessionmaker
    if _engine:
        await _engine.dispose()
        _engine = None
        _sessionmaker = None
    logger.info("Database connection closed")
