from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import Pagination, get_current_user, pagination
from app.errors import NOT_FOUND, PARAM_ERROR, STATE_CONFLICT, ApiError, ok
from app.models import (
    Agent, AgentKBBinding, AgentModelBinding, AgentSkillBinding, ChatSession, ExecutionTrace,
    FeishuBot, MemoryConfig, MemoryEntry, Message, RoleFileVersion, SkillInstallRequest,
)
from app.schemas import AgentIn, AgentUpdateIn, SessionCreateIn, StatusIn
from app.serializers import (
    agent_out, kb_binding_out, memory_config_out, model_binding_out, role_file_out, session_out, skill_binding_out,
)
from app.services import audit
from app.services.memory import get_or_create_config

router = APIRouter(prefix="/agents", tags=["agents"])

FILE_TYPES = ["Agent.md", "USER.md", "IDENTITY.md", "SOUL.md"]


def _normalize_file_type(ft: str) -> str:
    ft = (ft or "").strip()
    low = ft.lower()
    mapping = {"agent": "Agent.md", "agent.md": "Agent.md", "user": "USER.md", "user.md": "USER.md",
               "identity": "IDENTITY.md", "identity.md": "IDENTITY.md", "soul": "SOUL.md", "soul.md": "SOUL.md"}
    if low in mapping:
        return mapping[low]
    if ft in FILE_TYPES:
        return ft
    raise ApiError(PARAM_ERROR, "不支持的角色文件类型")


def _sessions_count(db: Session, agent_id: str) -> int:
    return db.execute(select(func.count()).select_from(ChatSession).where(ChatSession.agent_id == agent_id)).scalar() or 0


@router.get("")
def list_agents(status: Annotated[str, Query()] = "all", name: str = "", pg: Pagination = Depends(pagination),
                db: Session = Depends(get_db), user=Depends(get_current_user)):
    stmt = select(Agent)
    if status and status != "all":
        stmt = stmt.where(Agent.status == status)
    else:
        stmt = stmt.where(Agent.status != "deleted")
    if name:
        stmt = stmt.where(Agent.name.ilike(f"%{name}%"))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = db.execute(stmt.order_by(Agent.created_at.desc()).offset(pg.offset).limit(pg.page_size)).scalars().all()
    items = [agent_out(a, sessions_count=_sessions_count(db, a.id)) for a in rows]
    return ok({"items": items, "total": total, "page": pg.page, "page_size": pg.page_size})


@router.post("")
def create_agent(body: AgentIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = Agent(name=body.name, description=body.description, avatar=body.avatar, status="draft")
    db.add(agent)
    db.commit()
    db.refresh(agent)
    get_or_create_config(db, agent.id)
    audit.record(db, operator=user.username, action="agent.create", target_type="agent", target_id=agent.id,
                 detail={"name": agent.name})
    return ok(agent_out(agent), "Agent 已创建")


@router.get("/{agent_id}")
def get_agent(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    role_files = {}
    for ft in FILE_TYPES:
        rf = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == agent.id, RoleFileVersion.file_type == ft)
                        .order_by(RoleFileVersion.version.desc())).scalars().first()
        if rf:
            role_files[ft] = role_file_out(rf)
    skills = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent.id)).scalars().all()
    kbs = db.execute(select(AgentKBBinding).where(AgentKBBinding.agent_id == agent.id)).scalars().all()
    cfg = get_or_create_config(db, agent.id)
    bot = db.execute(select(FeishuBot).where(FeishuBot.agent_id == agent.id)).scalar_one_or_none()
    data = agent_out(agent, sessions_count=_sessions_count(db, agent.id))
    data.update({
        "role_files": role_files,
        "model": model_binding_out(agent.model_binding),
        "skills": [skill_binding_out(b) for b in skills],
        "knowledge_bases": [kb_binding_out(b) for b in kbs],
        "memory_config": memory_config_out(cfg),
        "feishu_bot": {"id": bot.id, "name": bot.name, "status": bot.status} if bot else None,
    })
    return ok(data)


@router.put("/{agent_id}")
def update_agent(agent_id: str, body: AgentUpdateIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    for f in ("name", "description", "avatar"):
        v = getattr(body, f)
        if v is not None:
            setattr(agent, f, v)
    db.commit()
    db.refresh(agent)
    audit.record(db, operator=user.username, action="agent.update", target_type="agent", target_id=agent.id)
    return ok(agent_out(agent), "已更新")


def _purge_agent(db: Session, agent: Agent, user) -> dict:
    sids = [s.id for s in db.execute(select(ChatSession).where(ChatSession.agent_id == agent.id)).scalars()]
    counts = {"sessions": len(sids)}
    if sids:
        counts["messages"] = db.execute(delete(Message).where(Message.session_id.in_(sids))).rowcount or 0
        counts["traces"] = db.execute(delete(ExecutionTrace).where(ExecutionTrace.session_id.in_(sids))).rowcount or 0
        counts["memories"] = db.execute(delete(MemoryEntry).where(MemoryEntry.agent_id == agent.id)).rowcount or 0
        db.execute(delete(SkillInstallRequest).where(SkillInstallRequest.agent_id == agent.id))
        db.execute(delete(ChatSession).where(ChatSession.id.in_(sids)))
    # detach the bot before deleting the agent (unique agent_id FK)
    bot = db.execute(select(FeishuBot).where(FeishuBot.agent_id == agent.id)).scalar_one_or_none()
    if bot:
        bot.agent_id = None
        bot.status = "disconnected"
        db.flush()
    db.execute(delete(RoleFileVersion).where(RoleFileVersion.agent_id == agent.id))
    db.execute(delete(AgentModelBinding).where(AgentModelBinding.agent_id == agent.id))
    db.execute(delete(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent.id))
    db.execute(delete(AgentKBBinding).where(AgentKBBinding.agent_id == agent.id))
    db.execute(delete(MemoryConfig).where(MemoryConfig.agent_id == agent.id))
    db.execute(delete(Agent).where(Agent.id == agent.id))
    db.commit()
    import shutil
    from app.config import settings
    ws = settings.workspaces_dir / agent.id
    if ws.exists():
        shutil.rmtree(ws, ignore_errors=True)
    return counts


@router.delete("/{agent_id}")
def delete_agent(agent_id: str, purge: bool = False, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    active = db.execute(select(func.count()).select_from(ChatSession).where(
        ChatSession.agent_id == agent.id, ChatSession.status.in_(("running", "interrupted")))).scalar() or 0
    if active:
        raise ApiError(STATE_CONFLICT, "存在执行中或待续跑的会话，无法删除")
    if purge:
        counts = _purge_agent(db, agent, user)
        audit.record(db, operator=user.username, action="agent.purge", target_type="agent", target_id=agent_id, detail=counts)
        return ok({"purged": True, **counts}, "已彻底删除")
    if agent.status == "active":
        raise ApiError(STATE_CONFLICT, "请先停用 Agent 再删除")
    agent.status = "deleted"
    db.commit()
    audit.record(db, operator=user.username, action="agent.delete", target_type="agent", target_id=agent.id)
    return ok({"id": agent.id, "status": "deleted"}, "已删除")


@router.patch("/{agent_id}/status")
def change_status(agent_id: str, body: StatusIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent:
        raise ApiError(NOT_FOUND, "Agent 不存在")
    action = body.action
    if action in ("activate", "restore"):
        if action == "activate" and not agent.model_binding:
            raise ApiError(STATE_CONFLICT, "启用前需先绑定模型")
        agent.status = "active" if action == "activate" else "draft"
        act = "agent." + action
    elif action == "deactivate":
        if agent.status != "active":
            raise ApiError(STATE_CONFLICT, "只有 active 状态可以停用")
        agent.status = "inactive"
        act = "agent.deactivate"
    else:
        raise ApiError(PARAM_ERROR, "不支持的操作")
    db.commit()
    db.refresh(agent)
    audit.record(db, operator=user.username, action=act, target_type="agent", target_id=agent.id)
    return ok(agent_out(agent), "状态已更新")


@router.post("/{agent_id}/duplicate")
def duplicate_agent(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    src = db.get(Agent, agent_id)
    if not src or src.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    new = Agent(name=f"{src.name} (副本)", description=src.description, avatar=src.avatar, status="draft")
    db.add(new)
    db.flush()
    # copy latest role files
    for ft in FILE_TYPES:
        rf = db.execute(select(RoleFileVersion).where(RoleFileVersion.agent_id == src.id, RoleFileVersion.file_type == ft)
                        .order_by(RoleFileVersion.version.desc())).scalars().first()
        if rf:
            db.add(RoleFileVersion(agent_id=new.id, file_type=ft, content=rf.content, version=1, operator=user.username))
    if src.model_binding:
        b = src.model_binding
        db.add(AgentModelBinding(agent_id=new.id, provider_id=b.provider_id, model_name=b.model_name,
                                 temperature=b.temperature, max_tokens=b.max_tokens, top_p=b.top_p))
    for sb in db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == src.id)).scalars():
        db.add(AgentSkillBinding(agent_id=new.id, skill_id=sb.skill_id, enabled=sb.enabled, bound_version=sb.bound_version))
    for kb in db.execute(select(AgentKBBinding).where(AgentKBBinding.agent_id == src.id)).scalars():
        db.add(AgentKBBinding(agent_id=new.id, kb_id=kb.kb_id, top_k=kb.top_k, similarity_threshold=kb.similarity_threshold))
    cfg = get_or_create_config(db, src.id)
    db.add(MemoryConfig(agent_id=new.id, agent_scope_enabled=cfg.agent_scope_enabled,
                        user_scope_enabled=cfg.user_scope_enabled, session_scope_enabled=cfg.session_scope_enabled,
                        write_strategy=cfg.write_strategy))
    db.commit()
    db.refresh(new)
    audit.record(db, operator=user.username, action="agent.duplicate", target_type="agent", target_id=new.id,
                 detail={"source": src.id})
    return ok(agent_out(new), "已复制")


@router.get("/{agent_id}/sessions")
def list_agent_sessions(agent_id: str, status: str = "", db: Session = Depends(get_db), user=Depends(get_current_user)):
    get_by_id = db.get(Agent, agent_id)
    if not get_by_id:
        raise ApiError(NOT_FOUND, "Agent 不存在")
    stmt = select(ChatSession).where(ChatSession.agent_id == agent_id)
    if status and status != "all":
        stmt = stmt.where(ChatSession.status == status)
    rows = db.execute(stmt.order_by(ChatSession.created_at.desc())).scalars().all()
    items = []
    for s in rows:
        mc = db.execute(select(func.count()).select_from(Message).where(Message.session_id == s.id)).scalar() or 0
        items.append(session_out(s, agent_name=get_by_id.name, message_count=mc))
    return ok({"items": items, "total": len(items), "page": 1, "page_size": len(items)})


@router.post("/{agent_id}/sessions")
def create_session(agent_id: str, body: SessionCreateIn | None = None, db: Session = Depends(get_db),
                   user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    if agent.status != "active":
        raise ApiError(STATE_CONFLICT, "Agent 未启用，无法创建会话")
    title = body.title if body is not None else ""
    s = ChatSession(agent_id=agent_id, user_id=user.username, title=title or "新对话", source="web", status="idle")
    db.add(s)
    db.commit()
    db.refresh(s)
    audit.record(db, operator=user.username, action="session.create", target_type="session", target_id=s.id)
    return ok(session_out(s, agent_name=agent.name), "会话已创建")
