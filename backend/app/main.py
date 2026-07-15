"""
智汇电商 - FastAPI 应用入口
基于RAG增强的多智能体协同决策系统

启动命令:
    uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from app.api import api_router
from app.config import get_settings
from app.models.response import success

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期管理 — 启动时预初始化所有组件"""
    logger.info(f"{settings.APP_NAME} v{settings.APP_VERSION} starting [{settings.ENVIRONMENT}]")

    # ── 1. 数据库 ──
    from app.models.database import init_db
    await init_db()
    logger.info("  [OK] Database")

    # ── 2. 敏感词过滤器 ──
    from app.middleware.sensitive import get_filter
    get_filter()
    logger.info("  [OK] SensitiveFilter")

    # ── 3. 预编译 LangGraph 工作流 ──
    from app.graph.workflow import get_workflow
    get_workflow()
    logger.info("  [OK] LangGraph Workflow")

    # ── 4. 预初始化 6 个 Agent ──
    from app.agents.sql_agent import get_sql_agent
    from app.agents.chart_agent import get_chart_agent
    from app.agents.rag_agent import get_rag_agent
    from app.agents.file_agent import get_file_agent
    from app.agents.predict_agent import get_predict_agent
    from app.agents.email_agent import get_email_agent

    get_sql_agent()
    get_chart_agent()
    get_rag_agent()
    get_file_agent()
    get_predict_agent()
    get_email_agent()
    logger.info("  [OK] 6 Agents initialized")

    # ── 5. ModelManager ──
    from app.utils.model_manager import get_model_manager
    get_model_manager()
    logger.info("  [OK] ModelManager")

    logger.info(f"  Ready. Docs: http://0.0.0.0:8000/docs")

    yield

    # ── 关闭时清理 ──
    from app.models.database import close_db
    await close_db()
    logger.info(f"{settings.APP_NAME} shut down")


def create_app() -> FastAPI:
    """创建并配置 FastAPI 应用"""

    app = FastAPI(
        title=f"{settings.APP_NAME} API",
        version=settings.APP_VERSION,
        description="RAG增强的多智能体协同决策系统 — 6 Agent + LangGraph 编排",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 注册路由
    app.include_router(api_router, prefix="/api")

    return app


# ── 应用实例 ──
app = create_app()


# ── 根路由 ──
@app.get("/")
async def root():
    return success(data={
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    })
