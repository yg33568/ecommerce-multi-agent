# """
# JWT 认证中间件
# - create_access_token: 签发 token
# - get_current_user:    FastAPI 依赖注入，从请求头解析用户
# """
#
# from datetime import datetime, timedelta, timezone
# from typing import Optional
#
# from fastapi import Depends, HTTPException, status
# from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
# from jose import JWTError, jwt
# from loguru import logger
# from sqlalchemy import select
# from sqlalchemy.ext.asyncio import AsyncSession
#
# from app.config import get_settings
# from app.models.database import get_sessionmaker
# from app.models.user import User
#
# settings = get_settings()
# security_scheme = HTTPBearer(auto_error=False)
#
#
# # ──────────────────────────────────────────────
# # Token 工具
# # ──────────────────────────────────────────────
#
# def create_access_token(user_id: int, username: str, role: str) -> str:
#     """签发 JWT access token"""
#     expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
#     payload = {
#         "sub": str(user_id),
#         "username": username,
#         "role": role,
#         "exp": expire,
#         "iat": datetime.now(timezone.utc),
#     }
#     return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
#
#
# def decode_token(token: str) -> Optional[dict]:
#     """解码 JWT token，失败返回 None"""
#     try:
#         return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
#     except JWTError:
#         return None
#
#
# # ──────────────────────────────────────────────
# # FastAPI 依赖：从请求中获取当前用户
# # ──────────────────────────────────────────────
#
# async def get_current_user(
#     credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
# ) -> User:
#     """
#     解析 Authorization: Bearer <token>，返回数据库中的 User 对象。
#     未认证 → 401
#     """
#     if credentials is None:
#         raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请提供认证凭证")
#     token = credentials.credentials
#     payload = decode_token(token)
#     if payload is None:
#         raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证凭证")
#
#     user_id = payload.get("sub")
#     if user_id is None:
#         raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证凭证")
#
#     sessionmaker = get_sessionmaker()
#     async with sessionmaker() as session:
#         stmt = select(User).where(User.user_id == int(user_id))
#         result = await session.execute(stmt)
#         user = result.scalar_one_or_none()
#
#     if user is None:
#         raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")
#
#     return user
#
#
# async def get_optional_user(
#     credentials: HTTPAuthorizationCredentials | None = Depends(security_scheme),
# ) -> User | None:
#     """
#     可选认证：有 token 则解析用户，无 token 返回 None（不报 401）
#     用于 chat 等允许未登录访问的接口。
#     """
#     if credentials is None:
#         return None
#     try:
#         return await get_current_user(credentials)
#     except HTTPException:
#         return None
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from sqlalchemy import select

from app.config import get_settings
from app.models.database import get_sessionmaker
from app.models.user import User

settings = get_settings()
security_scheme = HTTPBearer(auto_error=False)


def create_access_token(user_id: int, username: str, role: str) -> str:
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "username": username,
        "role": role,
        "exp": expire,
        "iat": datetime.now(timezone.utc),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError:
        return None


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
) -> User:
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="请提供认证凭证")

    payload = decode_token(credentials.credentials)
    if payload is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证凭证")

    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="无效的认证凭证")

    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        stmt = select(User).where(User.user_id == int(user_id))
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()

    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="用户不存在")

    return user


async def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security_scheme),
) -> Optional[User]:
    if credentials is None:
        return None
    try:
        return await get_current_user(credentials)
    except HTTPException:
        return None