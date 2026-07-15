# """
# RBAC 权限管理
#
# 角色层级:
#     ADMIN   - 运营总监: 全部权限
#     MANAGER - 区域经理: 销售数据查询、预测
#     ANALYST - 数据分析师: 查询、绘图、分析
#     VISITOR - 普通访客: 仅知识库问答
#
# 用法:
#     @require_permission("sales:read")
#     async def protected_endpoint(...):
#         ...
# """
#
# from enum import Enum
# from functools import wraps
# from typing import Callable
#
# from fastapi import HTTPException, status
#
# from app.models.user import User
#
#
# # ──────────────────────────────────────────────
# # 角色枚举
# # ──────────────────────────────────────────────
#
# class Role(str, Enum):
#     ADMIN = "ADMIN"       # 运营总监
#     MANAGER = "MANAGER"   # 区域经理
#     ANALYST = "ANALYST"   # 数据分析师
#     VISITOR = "VISITOR"   # 普通访客
#
#
# # ──────────────────────────────────────────────
# # 权限常量
# # ──────────────────────────────────────────────
#
# class Permissions:
#     """权限标识: "resource:action" """
#     # 销售
#     SALES_READ = "sales:read"
#     SALES_PREDICT = "sales:predict"
#
#     # 数据
#     DATA_READ = "data:read"
#     DATA_EXPORT = "data:export"
#
#     # 图表
#     CHART_VIEW = "chart:view"
#     CHART_CREATE = "chart:create"
#
#     # 分析
#     ANALYSIS_RUN = "analysis:run"
#     ANALYSIS_REPORT = "analysis:report"
#
#     # 知识库
#     KNOWLEDGE_QUERY = "knowledge:query"
#
#     # 系统管理
#     ADMIN_ALL = "admin:*"
#     USER_MANAGE = "admin:users"
#
#
# # ──────────────────────────────────────────────
# # 角色 → 权限集合
# # ──────────────────────────────────────────────
#
# ROLE_PERMISSIONS: dict[Role, set[str]] = {
#     Role.ADMIN: {
#         Permissions.ADMIN_ALL,
#         Permissions.USER_MANAGE,
#         Permissions.SALES_READ,
#         Permissions.SALES_PREDICT,
#         Permissions.DATA_READ,
#         Permissions.DATA_EXPORT,
#         Permissions.CHART_VIEW,
#         Permissions.CHART_CREATE,
#         Permissions.ANALYSIS_RUN,
#         Permissions.ANALYSIS_REPORT,
#         Permissions.KNOWLEDGE_QUERY,
#     },
#     Role.MANAGER: {
#         Permissions.DATA_READ,
#         Permissions.CHART_VIEW,
#         Permissions.CHART_CREATE,
#         Permissions.SALES_READ,
#         Permissions.SALES_PREDICT,
#         Permissions.ANALYSIS_REPORT,
#         Permissions.KNOWLEDGE_QUERY,
#     },
#     Role.ANALYST: {
#         Permissions.DATA_READ,
#         Permissions.CHART_VIEW,
#         Permissions.CHART_CREATE,
#         Permissions.ANALYSIS_RUN,
#         Permissions.KNOWLEDGE_QUERY,
#     },
#     Role.VISITOR: {
#         Permissions.DATA_READ,
#         Permissions.CHART_VIEW,
#         Permissions.CHART_CREATE,
#     },
# }
#
#
# # ──────────────────────────────────────────────
# # 权限查询
# # ──────────────────────────────────────────────
#
# def has_permission(user: User, permission: str) -> bool:
#     """检查用户是否拥有某个权限"""
#     role = Role(user.role) if isinstance(user.role, str) else user.role
#     perms = ROLE_PERMISSIONS.get(role, set())
#     return permission in perms or Permissions.ADMIN_ALL in perms
#
#
# def get_role_permissions(role: Role) -> set[str]:
#     """获取某个角色的全部权限"""
#     return ROLE_PERMISSIONS.get(role, set())
#
#
# # ──────────────────────────────────────────────
# # 装饰器：保护接口
# # ──────────────────────────────────────────────
#
# def require_permission(permission: str):
#     """
#     接口权限保护装饰器
#
#     用法:
#         @router.get("/sales")
#         @require_permission(Permissions.SALES_READ)
#         async def get_sales(current_user: User = Depends(get_current_user)):
#             ...
#     """
#     def decorator(func: Callable):
#         @wraps(func)
#         async def wrapper(*args, **kwargs):
#             # 从 kwargs 中查找 User 类型的参数（由 get_current_user 注入）
#             user: User | None = None
#             for val in kwargs.values():
#                 if isinstance(val, User):
#                     user = val
#                     break
#
#             if user is None:
#                 raise HTTPException(
#                     status_code=status.HTTP_401_UNAUTHORIZED,
#                     detail="请先登录",
#                 )
#
#             if not has_permission(user, permission):
#                 raise HTTPException(
#                     status_code=status.HTTP_403_FORBIDDEN,
#                     detail=f"权限不足，需要: {permission}，当前角色: {user.role}",
#                 )
#
#             return await func(*args, **kwargs)
#
#         return wrapper
#
#     return decorator
"""
权限管理 —— 简化版：只分管理员和普通用户
"""
"""
RBAC 权限管理
"""

from enum import Enum
from functools import wraps
from typing import Set, Optional
from fastapi import HTTPException, status

from app.models.user import User


class Role(str, Enum):
    ADMIN = "ADMIN"
    MANAGER = "MANAGER"
    ANALYST = "ANALYST"
    VISITOR = "VISITOR"


class Permissions:
    """权限标识"""
    SALES_READ = "sales:read"
    SALES_PREDICT = "sales:predict"
    DATA_READ = "data:read"
    DATA_EXPORT = "data:export"
    CHART_VIEW = "chart:view"
    CHART_CREATE = "chart:create"
    ANALYSIS_RUN = "analysis:run"
    ANALYSIS_REPORT = "analysis:report"
    KNOWLEDGE_QUERY = "knowledge:query"
    ADMIN_ALL = "admin:*"
    USER_MANAGE = "admin:users"


ROLE_PERMISSIONS = {
    Role.ADMIN: {
        Permissions.ADMIN_ALL,
        Permissions.USER_MANAGE,
        Permissions.SALES_READ,
        Permissions.SALES_PREDICT,
        Permissions.DATA_READ,
        Permissions.DATA_EXPORT,
        Permissions.CHART_VIEW,
        Permissions.CHART_CREATE,
        Permissions.ANALYSIS_RUN,
        Permissions.ANALYSIS_REPORT,
        Permissions.KNOWLEDGE_QUERY,
    },
    Role.MANAGER: {
        Permissions.DATA_READ,
        Permissions.CHART_VIEW,
        Permissions.CHART_CREATE,
        Permissions.SALES_READ,
        Permissions.SALES_PREDICT,
        Permissions.ANALYSIS_REPORT,
        Permissions.KNOWLEDGE_QUERY,
    },
    Role.ANALYST: {
        Permissions.DATA_READ,
        Permissions.CHART_VIEW,
        Permissions.CHART_CREATE,
        Permissions.ANALYSIS_RUN,
        Permissions.KNOWLEDGE_QUERY,
    },
    Role.VISITOR: {
        Permissions.DATA_READ,
        Permissions.CHART_VIEW,
    },
}


def has_permission(user: User, permission: str) -> bool:
    if user is None:
        return False
    try:
        role = Role(user.role) if isinstance(user.role, str) else user.role
    except ValueError:
        role = Role.VISITOR
    perms = ROLE_PERMISSIONS.get(role, set())
    return permission in perms or Permissions.ADMIN_ALL in perms


def get_role_permissions(role: Role) -> Set[str]:
    return ROLE_PERMISSIONS.get(role, set())


def require_permission(permission: str):
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            user: Optional[User] = None
            for val in kwargs.values():
                if isinstance(val, User):
                    user = val
                    break
            if user is None:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请先登录")
            if not has_permission(user, permission):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"权限不足，需要: {permission}，当前角色: {user.role}",
                )
            return await func(*args, **kwargs)
        return wrapper
    return decorator
