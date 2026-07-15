"""
健康检查接口
"""

from fastapi import APIRouter

from app.models.response import success

router = APIRouter()


@router.get("/health")
async def health_check():
    """GET /api/health - 健康检查"""
    return success(data={"status": "running"})
