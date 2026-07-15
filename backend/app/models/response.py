"""
统一响应模型
所有 API 接口统一返回此格式:

    {
        "code": 200,
        "message": "success",
        "data": { ... }
    }
"""

from typing import Any, Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """统一 API 响应"""

    code: int = 200
    message: str = "success"
    data: T | None = None

    class Config:
        json_schema_extra = {
            "example": {
                "code": 200,
                "message": "success",
                "data": None,
            }
        }


# --- 快捷工厂函数 ---

def success(data: Any = None, message: str = "success") -> dict:
    """200 成功响应"""
    return {"code": 200, "message": message, "data": data}


def created(data: Any = None, message: str = "created") -> dict:
    """201 创建成功"""
    return {"code": 201, "message": message, "data": data}


def error(code: int = 500, message: str = "服务器内部错误", data: Any = None) -> dict:
    """通用错误响应"""
    return {"code": code, "message": message, "data": data}


def bad_request(message: str = "请求参数错误") -> dict:
    """400 错误"""
    return {"code": 400, "message": message, "data": None}


def unauthorized(message: str = "未授权访问") -> dict:
    """401 错误"""
    return {"code": 401, "message": message, "data": None}


def forbidden(message: str = "禁止访问") -> dict:
    """403 错误"""
    return {"code": 403, "message": message, "data": None}


def not_found(message: str = "资源不存在") -> dict:
    """404 错误"""
    return {"code": 404, "message": message, "data": None}
