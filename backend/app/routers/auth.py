from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.deps import get_current_user
from app.errors import UNAUTHORIZED, ApiError, ok
from app.models import RevokedToken, User
from app.schemas import LoginIn
from app.security import create_token, decode_token, verify_password
from app.serializers import user_out
from app.services import audit

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.username == body.username)).scalar_one_or_none()
    if not user or not verify_password(body.password, user.password_hash):
        raise ApiError(UNAUTHORIZED, "用户名或密码错误")
    token, _exp, _jti = create_token(user)
    audit.record(db, operator=user.username, action="login", target_type="user", target_id=user.id)
    return ok({"access_token": token, "token_type": "bearer",
               "expires_in": settings.JWT_EXPIRE_MINUTES * 60, "user": user_out(user)}, "登录成功")


@router.post("/logout")
def logout(user: User = Depends(get_current_user), db: Session = Depends(get_db),
           authorization: str | None = Header(default=None)):
    token = (authorization or "")[7:].strip()
    payload = decode_token(token) or {}
    jti = payload.get("jti", "")
    if jti:
        db.merge(RevokedToken(jti=jti, expires_at=datetime.now(UTC)))
        db.commit()
    audit.record(db, operator=user.username, action="logout", target_type="user", target_id=user.id)
    return ok(None, "已登出")


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return ok(user_out(user))
