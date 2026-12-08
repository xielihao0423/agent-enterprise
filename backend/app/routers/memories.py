from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.errors import APIError
from app.models import Agent, LongTermMemory, Session as ChatSession, User
from app.schemas import MemoryCreate, MemoryResponse, Page
from app.security import require_admin
from app.utils import get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/agents", tags=["long-term-memory"])


def validate_memory_scope(db: Session, agent_id: int, payload: MemoryCreate) -> None:
    get_object_or_404(db, Agent, agent_id)
    if payload.scope == "user" and payload.user_id is None:
        raise APIError("VALIDATION_ERROR", "用户级记忆必须提供 user_id", 422)
    if payload.scope == "session":
        if payload.session_id is None:
            raise APIError("VALIDATION_ERROR", "会话级记忆必须提供 session_id", 422)
        session = get_object_or_404(db, ChatSession, payload.session_id)
        if session.agent_id != agent_id:
            raise APIError("VALIDATION_ERROR", "会话不属于该 Agent", 422)
    if payload.scope == "agent" and (payload.user_id is not None or payload.session_id is not None):
        raise APIError("VALIDATION_ERROR", "Agent 级记忆不能绑定 user_id 或 session_id", 422)


@router.get("/{agent_id}/memories", response_model=Page[MemoryResponse])
def list_memories(
    agent_id: int,
    scope: str | None = None,
    user_id: int | None = None,
    session_id: int | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, Agent, agent_id)
    query = db.query(LongTermMemory).where(LongTermMemory.agent_id == agent_id)
    if scope:
        query = query.where(LongTermMemory.scope == scope)
    if user_id is not None:
        query = query.where(LongTermMemory.user_id == user_id)
    if session_id is not None:
        query = query.where(LongTermMemory.session_id == session_id)
    return page_response(paginate(query, page, page_size), MemoryResponse.model_validate)


@router.post("/{agent_id}/memories", response_model=MemoryResponse, status_code=201)
def create_memory(
    agent_id: int,
    payload: MemoryCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    validate_memory_scope(db, agent_id, payload)
    memory = LongTermMemory(
        agent_id=agent_id,
        scope=payload.scope,
        user_id=payload.user_id,
        session_id=payload.session_id,
        content=payload.content,
        source=payload.source,
        relevance_score=1.0,
    )
    db.add(memory)
    db.flush()
    record_audit(db, user.username, "create_memory", "long_term_memory", memory.id, {"scope": memory.scope})
    db.commit()
    return MemoryResponse.model_validate(memory)


@router.delete("/{agent_id}/memories", status_code=204)
def clear_memories(
    agent_id: int,
    scope: str | None = None,
    user_id: int | None = None,
    session_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, Agent, agent_id)
    query = db.query(LongTermMemory).where(LongTermMemory.agent_id == agent_id)
    if scope:
        query = query.where(LongTermMemory.scope == scope)
    if user_id is not None:
        query = query.where(LongTermMemory.user_id == user_id)
    if session_id is not None:
        query = query.where(LongTermMemory.session_id == session_id)
    count = query.delete(synchronize_session=False)
    record_audit(db, user.username, "clear_memories", "agent", agent_id, {"scope": scope, "count": count})
    db.commit()
