from fastapi import APIRouter, Depends, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import (
    Agent,
    ExecutionTrace,
    FeishuBot,
    LongTermMemory,
    Message,
    ModelConfig,
    Session as ChatSession,
    TokenUsage,
    ToolCall,
    AgentKnowledgeBinding,
    AgentModelBinding,
    AgentSkillBinding,
    RoleFile,
    RoleFileVersion,
    User,
)
from app.schemas import (
    AgentCreate,
    AgentModelBindingRequest,
    AgentModelBindingResponse,
    AgentResponse,
    AgentSkillBindingResponse,
    AgentSkillBindingsRequest,
    AgentKnowledgeBindingsRequest,
    AgentUpdate,
    Page,
    RoleFileResponse,
    RoleFileUpdate,
    RoleFileVersionResponse,
)
from app.security import current_user, require_admin
from app.services import CAPABILITY_LLM, ROLE_FILE_TYPES
from app.utils import as_dict, get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/agents", tags=["agents"])
roles_router = APIRouter(prefix="/api/agents", tags=["role-files"])


def agent_response(agent: Agent) -> AgentResponse:
    return AgentResponse.model_validate(agent)


@router.get("", response_model=Page[AgentResponse])
def list_agents(
    status: str | None = None,
    keyword: str | None = None,
    include_deleted: bool = False,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(Agent)
    if status:
        query = query.where(Agent.status == status)
    elif not include_deleted:
        query = query.where(Agent.status != "deleted")
    if keyword:
        query = query.where(or_(Agent.name.ilike(f"%{keyword}%"), Agent.description.ilike(f"%{keyword}%")))
    return page_response(paginate(query, page, page_size), agent_response)


@router.post("", response_model=AgentResponse, status_code=201)
def create_agent(
    payload: AgentCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    agent = Agent(name=payload.name, description=payload.description, status="active")
    db.add(agent)
    db.flush()
    for role_type in ROLE_FILE_TYPES:
        db.add(RoleFile(agent_id=agent.id, file_type=role_type, content=""))
    record_audit(db, user.username, "create", "agent", agent.id, {"name": agent.name})
    db.commit()
    return agent_response(agent)


@router.get("/{agent_id}", response_model=AgentResponse)
def get_agent(agent_id: int, db: Session = Depends(get_db), user: User = Depends(current_user)):
    agent = get_object_or_404(db, Agent, agent_id)
    if user.role != "admin" and agent.status != "active":
        raise APIError("FORBIDDEN", "该 Agent 当前不可用", 403)
    return agent_response(agent)


@router.put("/{agent_id}", response_model=AgentResponse)
def update_agent(
    agent_id: int,
    payload: AgentUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    agent = get_object_or_404(db, Agent, agent_id)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(agent, field, value)
    record_audit(db, user.username, "update", "agent", agent.id, payload.model_dump(exclude_unset=True))
    db.commit()
    return agent_response(agent)


@router.delete("/{agent_id}", response_model=AgentResponse)
def delete_agent(
    agent_id: int,
    purge: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    agent = get_object_or_404(db, Agent, agent_id)
    if purge:
        try:
            record_audit(db, user.username, "purge", "agent", agent_id, {"name": agent.name})
            session_ids = [row[0] for row in db.query(ChatSession.id).where(ChatSession.agent_id == agent_id).all()]
            if session_ids:
                db.query(ToolCall).where(ToolCall.session_id.in_(session_ids)).delete(synchronize_session=False)
                db.query(ExecutionTrace).where(ExecutionTrace.session_id.in_(session_ids)).delete(synchronize_session=False)
                db.query(TokenUsage).where(TokenUsage.session_id.in_(session_ids)).delete(synchronize_session=False)
                db.query(Message).where(Message.session_id.in_(session_ids)).delete(synchronize_session=False)
                db.query(ChatSession).where(ChatSession.id.in_(session_ids)).delete(synchronize_session=False)
            db.query(ToolCall).where(ToolCall.agent_id == agent_id).delete(synchronize_session=False)
            db.query(ExecutionTrace).where(ExecutionTrace.agent_id == agent_id).delete(synchronize_session=False)
            db.query(TokenUsage).where(TokenUsage.agent_id == agent_id).delete(synchronize_session=False)
            db.query(LongTermMemory).where(LongTermMemory.agent_id == agent_id).delete(synchronize_session=False)
            db.query(RoleFileVersion).where(RoleFileVersion.agent_id == agent_id).delete(synchronize_session=False)
            db.query(RoleFile).where(RoleFile.agent_id == agent_id).delete(synchronize_session=False)
            db.query(AgentModelBinding).where(AgentModelBinding.agent_id == agent_id).delete(synchronize_session=False)
            db.query(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id).delete(synchronize_session=False)
            db.query(AgentKnowledgeBinding).where(AgentKnowledgeBinding.agent_id == agent_id).delete(synchronize_session=False)
            db.query(FeishuBot).where(FeishuBot.agent_id == agent_id).update({FeishuBot.agent_id: None}, synchronize_session=False)
            db.delete(agent)
            db.commit()
        except Exception as exc:
            db.rollback()
            raise APIError("INTERNAL_ERROR", "purge 关联数据清理失败，事务已回滚", 500, type(exc).__name__) from exc
        return agent_response(agent)
    agent.status = "deleted"
    record_audit(db, user.username, "soft_delete", "agent", agent.id, {})
    db.commit()
    return agent_response(agent)


@router.post("/{agent_id}/restore", response_model=AgentResponse)
def restore_agent(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    agent = get_object_or_404(db, Agent, agent_id)
    if agent.status != "deleted":
        raise APIError("VALIDATION_ERROR", "仅 deleted 状态的 Agent 可以恢复", 422)
    agent.status = "inactive"
    record_audit(db, user.username, "restore", "agent", agent.id, {})
    db.commit()
    return agent_response(agent)


@router.post("/{agent_id}/toggle", response_model=AgentResponse)
def toggle_agent(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    agent = get_object_or_404(db, Agent, agent_id)
    if agent.status == "deleted":
        raise APIError("VALIDATION_ERROR", "deleted Agent 需先恢复", 422)
    agent.status = "inactive" if agent.status == "active" else "active"
    record_audit(db, user.username, "toggle", "agent", agent.id, {"status": agent.status})
    db.commit()
    return agent_response(agent)


@router.post("/{agent_id}/duplicate", response_model=AgentResponse, status_code=201)
def duplicate_agent(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    source = get_object_or_404(db, Agent, agent_id)
    clone = Agent(name=f"{source.name} (副本)", description=source.description, status="inactive")
    db.add(clone)
    db.flush()
    for role_file in source.role_files:
        db.add(RoleFile(agent_id=clone.id, file_type=role_file.file_type, content=role_file.content))
    if source.model_binding:
        db.add(
            AgentModelBinding(
                agent_id=clone.id,
                model_id=source.model_binding.model_id,
                temperature=source.model_binding.temperature,
                max_tokens=source.model_binding.max_tokens,
                top_p=source.model_binding.top_p,
            )
        )
    for binding in source.skill_bindings:
        db.add(AgentSkillBinding(agent_id=clone.id, skill_id=binding.skill_id, status=binding.status))
    for binding in source.kb_bindings:
        db.add(
            AgentKnowledgeBinding(
                agent_id=clone.id,
                knowledge_base_id=binding.knowledge_base_id,
                top_k=binding.top_k,
                score_threshold=binding.score_threshold,
                status=binding.status,
            )
        )
    record_audit(db, user.username, "duplicate", "agent", clone.id, {"source_agent_id": source.id})
    db.commit()
    return agent_response(clone)


@roles_router.get("/{agent_id}/roles", response_model=list[RoleFileResponse])
def get_roles(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    agent = get_object_or_404(db, Agent, agent_id)
    agent_created_at = agent.created_at
    files = db.scalars(select(RoleFile).where(RoleFile.agent_id == agent_id)).all()
    by_type = {item.file_type: item for item in files}
    return [
        RoleFileResponse(
            file_type=role_type,
            content=by_type[role_type].content if role_type in by_type else "",
            version_count=by_type[role_type].version_count if role_type in by_type else 0,
            updated_at=by_type[role_type].updated_at if role_type in by_type else agent_created_at,
        )
        for role_type in ROLE_FILE_TYPES
    ]


def _get_or_create_role_file(db: Session, agent_id: int, file_type: str) -> RoleFile:
    if file_type not in ROLE_FILE_TYPES:
        raise APIError("NOT_FOUND", "角色文件类型不存在", 404)
    role_file = db.scalar(select(RoleFile).where(RoleFile.agent_id == agent_id, RoleFile.file_type == file_type))
    if role_file is None:
        role_file = RoleFile(agent_id=agent_id, file_type=file_type)
        db.add(role_file)
        db.flush()
    return role_file


@roles_router.put("/{agent_id}/roles/{file_type}", response_model=RoleFileResponse)
def update_role(
    agent_id: int,
    file_type: str,
    payload: RoleFileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, Agent, agent_id)
    role_file = _get_or_create_role_file(db, agent_id, file_type)
    role_file.content = payload.content
    role_file.version_count += 1
    db.add(RoleFileVersion(agent_id=agent_id, role_file_id=role_file.id, version_number=role_file.version_count, content=payload.content, author=user.username, note="update"))
    record_audit(db, user.username, "update_role_file", "agent", agent_id, {"file_type": file_type})
    db.commit()
    return RoleFileResponse(file_type=role_file.file_type, content=role_file.content, version_count=role_file.version_count, updated_at=role_file.updated_at)


@roles_router.get("/{agent_id}/roles/{file_type}/versions", response_model=Page[RoleFileVersionResponse])
def list_role_versions(
    agent_id: int,
    file_type: str,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    role_file = _get_or_create_role_file(db, agent_id, file_type)
    query = db.query(RoleFileVersion).where(RoleFileVersion.role_file_id == role_file.id).order_by(RoleFileVersion.version_number.desc())
    return page_response(paginate(query, page, page_size), RoleFileVersionResponse.model_validate)


@roles_router.post("/{agent_id}/roles/{file_type}/versions/{version_id}/restore", response_model=RoleFileResponse)
def restore_role_version(
    agent_id: int,
    file_type: str,
    version_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, Agent, agent_id)
    role_file = _get_or_create_role_file(db, agent_id, file_type)
    version = get_object_or_404(db, RoleFileVersion, version_id)
    if version.role_file_id != role_file.id:
        raise APIError("NOT_FOUND", "版本不属于该角色文件", 404)
    role_file.content = version.content
    role_file.version_count += 1
    db.add(RoleFileVersion(agent_id=agent_id, role_file_id=role_file.id, version_number=role_file.version_count, content=version.content, author=user.username, note=f"restore:{version.version_number}"))
    record_audit(db, user.username, "restore_role_file", "agent", agent_id, {"file_type": file_type})
    db.commit()
    return RoleFileResponse(file_type=role_file.file_type, content=role_file.content, version_count=role_file.version_count, updated_at=role_file.updated_at)


@router.get("/{agent_id}/model-binding", response_model=AgentModelBindingResponse | None)
def get_model_binding(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_object_or_404(db, Agent, agent_id)
    binding = db.scalar(select(AgentModelBinding).where(AgentModelBinding.agent_id == agent_id))
    if binding is None:
        return None
    return AgentModelBindingResponse(
        agent_id=binding.agent_id,
        model_id=binding.model_id,
        temperature=binding.temperature,
        max_tokens=binding.max_tokens,
        top_p=binding.top_p,
    )


@router.get("/{agent_id}/skill-bindings", response_model=list[AgentSkillBindingResponse])
def get_skill_bindings(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_object_or_404(db, Agent, agent_id)
    bindings = db.scalars(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id)).all()
    return [AgentSkillBindingResponse(skill_id=item.skill_id, status=item.status, name=item.skill.name) for item in bindings]


@router.get("/{agent_id}/kb-bindings", response_model=list[dict])
def get_kb_bindings(agent_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    get_object_or_404(db, Agent, agent_id)
    bindings = db.scalars(select(AgentKnowledgeBinding).where(AgentKnowledgeBinding.agent_id == agent_id)).all()
    return [as_dict(item) for item in bindings]


@router.put("/{agent_id}/model-binding", response_model=AgentModelBindingResponse)
def bind_model(
    agent_id: int,
    payload: AgentModelBindingRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, Agent, agent_id)
    model = get_object_or_404(db, ModelConfig, payload.model_id, "所选模型不存在或已删除，请刷新模型列表后重试")
    if not model.capabilities & CAPABILITY_LLM:
        raise APIError("VALIDATION_ERROR", "该模型配置不具备 LLM 能力，不能绑定 Agent", 422)
    binding = db.scalar(select(AgentModelBinding).where(AgentModelBinding.agent_id == agent_id))
    if binding is None:
        binding = AgentModelBinding(agent_id=agent_id)
        db.add(binding)
    binding.model_id = payload.model_id
    binding.temperature = payload.temperature
    binding.max_tokens = payload.max_tokens
    binding.top_p = payload.top_p
    record_audit(db, user.username, "bind_model", "agent", agent_id, {"model_id": payload.model_id})
    db.commit()
    return AgentModelBindingResponse(agent_id=agent_id, model_id=binding.model_id, temperature=binding.temperature, max_tokens=binding.max_tokens, top_p=binding.top_p)


@router.put("/{agent_id}/skill-bindings", response_model=list[AgentSkillBindingResponse])
def bind_skills(
    agent_id: int,
    payload: AgentSkillBindingsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    get_object_or_404(db, Agent, agent_id)
    existing = db.scalars(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id)).all()
    existing_by_skill = {item.skill_id: item for item in existing}
    keep = set(payload.skill_ids)
    for skill_id, binding in existing_by_skill.items():
        if skill_id not in keep:
            db.delete(binding)
    for skill_id in keep:
        if skill_id not in existing_by_skill:
            db.add(AgentSkillBinding(agent_id=agent_id, skill_id=skill_id, status="enabled"))
    db.commit()
    bindings = db.scalars(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id)).all()
    return [AgentSkillBindingResponse(skill_id=item.skill_id, status=item.status, name=item.skill.name) for item in bindings]


@router.post("/{agent_id}/skill-bindings/{skill_id}/toggle", response_model=AgentSkillBindingResponse)
def toggle_skill(agent_id: int, skill_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    binding = db.scalar(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id, AgentSkillBinding.skill_id == skill_id))
    if binding is None:
        raise APIError("NOT_FOUND", "Skill 绑定不存在", 404)
    binding.status = "disabled" if binding.status == "enabled" else "enabled"
    db.commit()
    return AgentSkillBindingResponse(skill_id=binding.skill_id, status=binding.status, name=binding.skill.name)


@router.put("/{agent_id}/kb-bindings", response_model=list[dict])
def bind_knowledge_bases(
    agent_id: int,
    payload: AgentKnowledgeBindingsRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    from app.models import KnowledgeBase

    get_object_or_404(db, Agent, agent_id)
    db.query(AgentKnowledgeBinding).where(AgentKnowledgeBinding.agent_id == agent_id).delete()
    for binding in payload.bindings:
        kb_id = binding.get("knowledge_base_id")
        get_object_or_404(db, KnowledgeBase, int(kb_id))
        db.add(
            AgentKnowledgeBinding(
                agent_id=agent_id,
                knowledge_base_id=int(kb_id),
                top_k=int(binding.get("top_k", 5)),
                score_threshold=float(binding.get("score_threshold", 0.1)),
                status=binding.get("status", "enabled"),
            )
        )
    db.commit()
    return [as_dict(item) for item in db.scalars(select(AgentKnowledgeBinding).where(AgentKnowledgeBinding.agent_id == agent_id)).all()]
