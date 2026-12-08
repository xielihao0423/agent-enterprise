"""Shared route helpers."""
from __future__ import annotations

from fastapi import Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import NOT_FOUND, ApiError
from app.models import Agent, User


def get_agent_or_404(db: Session, agent_id: str, *, allow_deleted: bool = False) -> Agent:
    agent = db.get(Agent, agent_id)
    if not agent or (agent.status == "deleted" and not allow_deleted):
        raise ApiError(NOT_FOUND, "Agent 不存在")
    return agent
