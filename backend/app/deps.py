"""FastAPI dependencies: DB, current user (JWT), pagination, ephemeral auth for SSE."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Header, Query
from sqlalchemy.orm import Session

from app.database import SessionLocal, get_db
from app.errors import UNAUTHORIZED, ApiError
from app.logging_setup import set_log_context
from app.models import RevokedToken, User
from app.security import decode_token


def _extract_token(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(UNAUTHORIZED, "未提供有效认证信息")
    return authorization[7:].strip()


def _resolve_user(db: Session, token: str) -> User:
    payload = decode_token(token)
    if not payload:
        raise ApiError(UNAUTHORIZED, "登录状态无效或已过期")
    jti = payload.get("jti", "")
    if jti and db.get(RevokedToken, jti):
        raise ApiError(UNAUTHORIZED, "登录状态已失效，请重新登录")
    user = db.get(User, payload.get("sub"))
    if not user:
        raise ApiError(UNAUTHORIZED, "用户不存在")
    set_log_context(user_id=user.username)
    return user


def get_current_user(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    return _resolve_user(db, _extract_token(authorization))


def get_current_user_ephemeral(authorization: str | None = Header(default=None)) -> User:
    db = SessionLocal()
    try:
        return _resolve_user(db, _extract_token(authorization))
    finally:
        db.close()


@dataclass
class Pagination:
    page: int
    page_size: int

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.page_size


def pagination(page: int = Query(1, ge=1), page_size: int = Query(20, ge=1, le=100)) -> Pagination:
    return Pagination(page=page, page_size=page_size)


def jwt_expires_at() -> datetime:
    return datetime.now(UTC)
