from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import NOT_FOUND, ApiError, ok
from app.models import Agent, RoleFileVersion
from app.routers.agents import FILE_TYPES, _normalize_file_type
from app.schemas import RoleFileIn
from app.serializers import role_file_out
from app.services import audit

router = APIRouter(prefix="/agents/{agent_id}/role-files", tags=["role-files"])


def _agent(db: Session, agent_id: str) -> Agent:
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    return agent


@router.get("")
def get_role_files(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    result = {}
    for ft in FILE_TYPES:
        rf = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == agent_id, RoleFileVersion.file_type == ft)
                        .order_by(RoleFileVersion.version.desc())).scalars().first()
        result[ft] = role_file_out(rf) if rf else {"file_type": ft, "content": "", "version": 0, "operator": "",
                                                   "created_at": None}
    return ok(result)


@router.put("/{file_type}")
def save_role_file(agent_id: str, file_type: str, body: RoleFileIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    ft = _normalize_file_type(file_type)
    cur = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == agent_id, RoleFileVersion.file_type == ft)
                     .order_by(RoleFileVersion.version.desc())).scalars().first()
    version = (cur.version + 1) if cur else 1
    rf = RoleFileVersion(agent_id=agent_id, file_type=ft, content=body.content, version=version, operator=user.username)
    db.add(rf)
    db.commit()
    db.refresh(rf)
    audit.record(db, operator=user.username, action="role_file.save", target_type="agent", target_id=agent_id,
                 detail={"file_type": ft, "version": version})
    return ok(role_file_out(rf), "已保存")


@router.get("/{file_type}/versions")
def list_versions(agent_id: str, file_type: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    ft = _normalize_file_type(file_type)
    rows = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == agent_id, RoleFileVersion.file_type == ft)
                      .order_by(RoleFileVersion.version.desc())).scalars().all()
    return ok([role_file_out(r) for r in rows])


@router.post("/{file_type}/versions/{version}/restore")
def restore_version(agent_id: str, file_type: str, version: int, db: Session = Depends(get_db), user=Depends(get_current_user)):
    _agent(db, agent_id)
    ft = _normalize_file_type(file_type)
    target = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == agent_id,
                                                      RoleFileVersion.file_type == ft,
                                                      RoleFileVersion.version == version)).scalars().first()
    if not target:
        raise ApiError(NOT_FOUND, "版本不存在")
    cur = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == agent_id, RoleFileVersion.file_type == ft)
                     .order_by(RoleFileVersion.version.desc())).scalars().first()
    new = RoleFileVersion(agent_id=agent_id, file_type=ft, content=target.content,
                          version=(cur.version + 1 if cur else 1), operator=user.username)
    db.add(new)
    db.commit()
    db.refresh(new)
    audit.record(db, operator=user.username, action="role_file.restore", target_type="agent", target_id=agent_id,
                 detail={"file_type": ft, "from_version": version})
    return ok(role_file_out(new), "已回溯")
