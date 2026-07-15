"""
API 路由模块 — 聚合所有子路由

POST /api/chat          — 统一智能问答
POST /api/upload        — 文件上传解析
POST /api/send-email    — 发送报告邮件
POST /api/auth/login    — 登录
GET  /api/agents/status — 系统状态
GET  /api/health        — 健康检查
"""

from fastapi import APIRouter

from app.api.health import router as health_router
from app.api.auth import router as auth_router
from app.api.chat import router as chat_router
from app.api.upload import router as upload_router
from app.api.test import router as test_router

api_router = APIRouter()
api_router.include_router(health_router, tags=["Health"])
api_router.include_router(auth_router, tags=["Auth"])
api_router.include_router(chat_router, tags=["Chat"])
api_router.include_router(upload_router, tags=["Upload"])
api_router.include_router(test_router, tags=["Test"])
