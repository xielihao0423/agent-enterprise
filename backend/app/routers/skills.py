from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user
from app.errors import NOT_FOUND, PARAM_ERROR, STATE_CONFLICT, ApiError, ok
from app.models import Agent, AgentSkillBinding, Skill, SkillInstallRequest
from app.schemas import SkillBindIn, SkillIn
from app.serializers import skill_binding_out, skill_out
from app.services import audit, external_skills
from app.services.skill_files import normalize_skill_name, write_skill_dir
from app.services.skill_presets import PRESETS, preset_by_slug

router = APIRouter(tags=["skills"])


@router.get("/skills")
def list_skills(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(Skill).order_by(Skill.created_at)).scalars().all()
    items = []
    for s in rows:
        d = skill_out(s)
        d["bound_agents"] = db.execute(select(func.count()).select_from(AgentSkillBinding)
                                       .where(AgentSkillBinding.skill_id == s.id)).scalar() or 0
        items.append(d)
    return ok({"items": items})


@router.post("/skills")
def create_skill(body: SkillIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    name = normalize_skill_name(body.name)
    if db.execute(select(Skill).where(Skill.name == name)).scalar_one_or_none():
        raise ApiError(STATE_CONFLICT, "技能名称已存在")
    s = Skill(name=name, description=body.description, version=body.version, source=body.source or "builtin",
              instructions=body.instructions)
    db.add(s)
    db.commit()
    db.refresh(s)
    write_skill_dir(s)
    audit.record(db, operator=user.username, action="skill.create", target_type="skill", target_id=s.id)
    return ok(skill_out(s), "已创建")


@router.put("/skills/{skill_id}")
def update_skill(skill_id: str, body: SkillIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = db.get(Skill, skill_id)
    if not s:
        raise ApiError(NOT_FOUND, "技能不存在")
    s.description = body.description
    s.version = body.version
    s.instructions = body.instructions
    db.commit()
    write_skill_dir(s)
    return ok(skill_out(s), "已更新")


@router.delete("/skills/{skill_id}")
def delete_skill(skill_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    s = db.get(Skill, skill_id)
    if not s:
        raise ApiError(NOT_FOUND, "技能不存在")
    bound = db.execute(select(func.count()).select_from(AgentSkillBinding).where(AgentSkillBinding.skill_id == skill_id)).scalar() or 0
    if bound:
        raise ApiError(STATE_CONFLICT, f"仍有 {bound} 个 Agent 绑定该技能")
    db.delete(s)
    db.commit()
    audit.record(db, operator=user.username, action="skill.delete", target_type="skill", target_id=skill_id)
    return ok({"id": skill_id, "deleted": True}, "已卸载")


@router.get("/skills/discovered")
def discovered(user=Depends(get_current_user)):
    return ok(external_skills.scan_library())


@router.get("/skills/discovered/detail")
def discovered_detail(path: str, user=Depends(get_current_user)):
    sk = external_skills.get_library_skill(path)
    if not sk:
        raise ApiError(NOT_FOUND, "技能不存在或不可访问")
    md = (__import__("pathlib").Path(sk.path) / "SKILL.md")
    return ok({**vars(sk), "content": md.read_text(encoding="utf-8") if md.is_file() else ""})


@router.get("/skills/presets")
def presets(user=Depends(get_current_user)):
    from app.config import settings
    return ok({"items": [{"slug": k, **v} for k, v in PRESETS.items()], "install_enabled": settings.SKILL_INSTALL_ENABLED})


@router.get("/skills/install-requests")
def list_requests(status: str = "", db: Session = Depends(get_db), user=Depends(get_current_user)):
    stmt = select(SkillInstallRequest)
    if status:
        stmt = stmt.where(SkillInstallRequest.status == status)
    rows = db.execute(stmt.order_by(SkillInstallRequest.created_at.desc())).scalars().all()
    return ok([{"id": r.id, "agent_id": r.agent_id, "skill_slug": r.skill_slug, "skill_url": r.skill_url,
                "status": r.status, "requested_by": r.requested_by, "reviewed_by": r.reviewed_by,
                "created_at": r.created_at.isoformat() if r.created_at else None} for r in rows])


def _ensure_preset_skill(db: Session, slug: str) -> Skill:
    preset = preset_by_slug(slug)
    if not preset:
        raise ApiError(PARAM_ERROR, "未知的预置技能")
    s = db.execute(select(Skill).where(Skill.name == slug)).scalar_one_or_none()
    if not s:
        s = Skill(name=slug, description=preset["description"], version="1.0.0", source=f"preset:{slug}",
                  instructions=preset["instructions"])
        db.add(s)
        db.commit()
        db.refresh(s)
    write_skill_dir(s)
    return s


def _bind(db: Session, agent_id: str, skill: Skill) -> AgentSkillBinding:
    existing = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id,
                                                          AgentSkillBinding.skill_id == skill.id)).scalar_one_or_none()
    if existing:
        existing.enabled = True
        existing.bound_version = skill.version
        return existing
    b = AgentSkillBinding(agent_id=agent_id, skill_id=skill.id, enabled=True, bound_version=skill.version)
    db.add(b)
    return b


@router.post("/skills/install-requests/url")
def create_url_request(payload: dict, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent_id = payload.get("agent_id", "")
    url = payload.get("url", "")
    if not agent_id or not url:
        raise ApiError(PARAM_ERROR, "缺少 agent_id 或 url")
    r = SkillInstallRequest(agent_id=agent_id, skill_url=url, status="pending", requested_by=user.username)
    db.add(r)
    db.commit()
    db.refresh(r)
    return ok({"id": r.id, "status": r.status}, "已提交安装申请")


@router.post("/skills/install-requests/{request_id}/approve")
def approve_request(request_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    r = db.get(SkillInstallRequest, request_id)
    if not r:
        raise ApiError(NOT_FOUND, "申请不存在")
    if r.status != "pending":
        raise ApiError(STATE_CONFLICT, "申请已处理")
    if r.skill_url:
        from app.services.skill_url import fetch_skill_md
        meta = fetch_skill_md(r.skill_url)
        name = normalize_skill_name(meta["name"])
        s = db.execute(select(Skill).where(Skill.name == name)).scalar_one_or_none()
        if not s:
            s = Skill(name=name, description=meta["description"], source=f"url:{meta.get('host', '')}",
                      instructions=meta["body"])
            db.add(s)
            db.commit()
            db.refresh(s)
        write_skill_dir(s)
    else:
        s = _ensure_preset_skill(db, r.skill_slug)
    _bind(db, r.agent_id, s)
    r.status = "approved"
    r.reviewed_by = user.username
    db.commit()
    audit.record(db, operator=user.username, action="skill.approve", target_type="skill", target_id=s.id,
                 detail={"request": request_id})
    return ok({"id": r.id, "status": r.status, "skill_id": s.id}, "已通过并绑定")


@router.post("/skills/install-requests/{request_id}/reject")
def reject_request(request_id: str, payload: dict | None = None, db: Session = Depends(get_db), user=Depends(get_current_user)):
    r = db.get(SkillInstallRequest, request_id)
    if not r:
        raise ApiError(NOT_FOUND, "申请不存在")
    r.status = "rejected"
    r.reviewed_by = user.username
    r.note = (payload or {}).get("note", "")
    db.commit()
    return ok({"id": r.id, "status": r.status}, "已拒绝")


@router.get("/agents/{agent_id}/skills")
def agent_skills(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent:
        raise ApiError(NOT_FOUND, "Agent 不存在")
    rows = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id)).scalars().all()
    return ok([skill_binding_out(b) for b in rows])


@router.post("/agents/{agent_id}/skills")
def bind_skill(agent_id: str, body: SkillBindIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent:
        raise ApiError(NOT_FOUND, "Agent 不存在")
    if body.skill_id:
        s = db.get(Skill, body.skill_id)
        if not s:
            raise ApiError(NOT_FOUND, "技能不存在")
    elif body.skill_path:
        sk = external_skills.get_library_skill(body.skill_path)
        if not sk or not sk.loadable:
            raise ApiError(PARAM_ERROR, "本机技能不可加载")
        s = db.execute(select(Skill).where(Skill.name == sk.name)).scalar_one_or_none()
        if not s:
            s = Skill(name=sk.name, description=sk.description, source=f"dir:{sk.path}",
                      instructions=f"外部技能，目录：{sk.path}")
            db.add(s)
            db.commit()
            db.refresh(s)
    else:
        raise ApiError(PARAM_ERROR, "需要 skill_id 或 skill_path")
    b = _bind(db, agent_id, s)
    db.commit()
    db.refresh(b)
    audit.record(db, operator=user.username, action="skill.bind", target_type="agent", target_id=agent_id,
                 detail={"skill": s.name})
    return ok(skill_binding_out(b), "已绑定")


@router.post("/agents/{agent_id}/skills/presets/{slug}")
def install_preset(agent_id: str, slug: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent:
        raise ApiError(NOT_FOUND, "Agent 不存在")
    s = _ensure_preset_skill(db, slug)
    b = _bind(db, agent_id, s)
    db.commit()
    db.refresh(b)
    return ok(skill_binding_out(b), "已安装并绑定")


@router.patch("/agents/{agent_id}/skills/{skill_id}")
def toggle_skill(agent_id: str, skill_id: str, payload: dict, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id,
                                                   AgentSkillBinding.skill_id == skill_id)).scalar_one_or_none()
    if not b:
        raise ApiError(NOT_FOUND, "绑定不存在")
    b.enabled = bool(payload.get("enabled", True))
    db.commit()
    return ok(skill_binding_out(b), "已更新")


@router.delete("/agents/{agent_id}/skills/{skill_id}")
def unbind_skill(agent_id: str, skill_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id,
                                                   AgentSkillBinding.skill_id == skill_id)).scalar_one_or_none()
    if not b:
        raise ApiError(NOT_FOUND, "绑定不存在")
    db.delete(b)
    db.commit()
    audit.record(db, operator=user.username, action="skill.unbind", target_type="agent", target_id=agent_id)
    return ok({"skill_id": skill_id, "unbound": True}, "已解绑")


@router.post("/agents/{agent_id}/skills/{skill_id}/upgrade")
def upgrade_skill(agent_id: str, skill_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    b = db.execute(select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id,
                                                   AgentSkillBinding.skill_id == skill_id)).scalar_one_or_none()
    if not b:
        raise ApiError(NOT_FOUND, "绑定不存在")
    s = db.get(Skill, skill_id)
    b.bound_version = s.version
    db.commit()
    return ok(skill_binding_out(b), "已升级到当前版本")
