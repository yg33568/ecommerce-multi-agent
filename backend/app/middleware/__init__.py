"""
Middleware 模块

- auth:       JWT 认证 (create_access_token, get_current_user)
- permission: RBAC 权限管理 (Role, Permissions, require_permission, has_permission)
- sensitive:  敏感词过滤 (SensitiveFilter, get_filter)
"""

from app.middleware.auth import create_access_token, get_current_user, decode_token
from app.middleware.permission import (
    Role, Permissions, has_permission,
    get_role_permissions, require_permission, ROLE_PERMISSIONS,
)
from app.middleware.sensitive import SensitiveFilter, FilterResult, get_filter

__all__ = [
    # auth
    "create_access_token", "get_current_user", "decode_token",
    # permission
    "Role", "Permissions", "has_permission",
    "get_role_permissions", "require_permission", "ROLE_PERMISSIONS",
    # sensitive
    "SensitiveFilter", "FilterResult", "get_filter",
]
