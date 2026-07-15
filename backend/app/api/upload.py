"""
文件上传接口

POST /api/upload   → 上传文件并返回解析摘要
"""

import shutil
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, Form
from loguru import logger

from app.agents.file_agent import get_file_agent
from app.models.response import success, error

router = APIRouter()

# 上传目录
UPLOAD_DIR = Path(__file__).resolve().parent.parent / "data" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


@router.post("/upload")
async def upload_file(
    file: UploadFile = File(..., description="上传文件 (PDF/Excel/CSV)"),
    summarize: bool = Form(default=True, description="是否生成LLM摘要"),
):
    """
    上传文件并返回解析结果 + 摘要

    支持: PDF / Excel (.xlsx) / CSV
    限制: 最大 20MB

    返回: { filename, type, statistics, summary, preview }
    """
    # 1. 类型校验
    suffix = Path(file.filename or "").suffix.lower()
    allowed = {".pdf", ".xlsx", ".xls", ".csv"}
    if suffix not in allowed:
        return error(code=400, message=f"不支持的文件类型: {suffix}。支持: {', '.join(allowed)}")

    # 2. 保存文件
    save_path = UPLOAD_DIR / file.filename
    try:
        with open(save_path, "wb") as f:
            shutil.copyfileobj(file.file, f)
        logger.info(f"文件已保存: {save_path}")
    except Exception as e:
        return error(code=500, message=f"文件保存失败: {str(e)}")

    # 3. 解析 + 摘要
    try:
        agent = get_file_agent()
        result = await agent.run(str(save_path), generate_summary=summarize)
        return success(data=result)
    except Exception as e:
        return error(code=500, message=f"文件处理失败: {str(e)}")
