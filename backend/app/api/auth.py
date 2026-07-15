"""
认证接口

POST /api/auth/login      → 登录获取 JWT token
GET  /api/auth/me         → 查看当前用户信息（需登录）
"""
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select

from app.middleware.auth import create_access_token, get_current_user
from app.models.database import get_sessionmaker
from app.models.response import success, unauthorized
from app.models.user import User
from app.utils.security import verify_password

router = APIRouter()


class LoginRequest(BaseModel):
    username: str
    password: str


@router.post("/auth/login")
async def login(body: LoginRequest):
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        stmt = select(User).where(User.username == body.username)
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()

        if user is None:
            return unauthorized(message="用户名或密码错误")

        if not verify_password(body.password, user.password_hash):
            return unauthorized(message="用户名或密码错误")

        role = user.role_name if user.role_name else "USER"
        token = create_access_token(user.id, user.username, role)

        return success(data={
            "access_token": token,
            "token_type": "bearer",
            "username": user.username,
            "role": role,
            "permissions": [],
        })


@router.get("/auth/me")
async def me(current_user: User = Depends(get_current_user)):
    return success(data={
        "id": current_user.id,
        "username": current_user.username,
        "role": current_user.role_name,
        "permissions": [],
    })