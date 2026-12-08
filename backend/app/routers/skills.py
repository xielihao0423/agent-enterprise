from pathlib import Path

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import Skill, User
from app.schemas import (
    Page,
    SkillCreate,
    SkillHubInstallRequest,
    SkillHubSearchRequest,
    SkillInstallURLRequest,
    SkillResponse,
    SkillUpdate,
)
from app.security import require_admin
from app.utils import as_dict, get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/skills", tags=["skills"])


def serialize_skill(skill: Skill) -> SkillResponse:
    data = as_dict(skill)
    data["upgrade_available"] = skill.latest_version != skill.version
    return SkillResponse.model_validate(data)


@router.get("", response_model=Page[SkillResponse])
def list_skills(
    source_type: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    query = db.query(Skill)
    if source_type:
        query = query.where(Skill.source_type == source_type)
    if status:
        query = query.where(Skill.status == status)
    if keyword:
        query = query.where(or_(Skill.name.ilike(f"%{keyword}%"), Skill.description.ilike(f"%{keyword}%")))
    return page_response(paginate(query, page, page_size), serialize_skill)


@router.post("", response_model=SkillResponse, status_code=201)
def create_skill(payload: SkillCreate, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if payload.source_type == "preset":
        raise APIError("FORBIDDEN", "预置 Skill 只能由系统初始化", 403)
    skill = Skill(**payload.model_dump())
    if skill.source_type == "external":
        skill.status = "pending"
        skill.requires_approval = True
    db.add(skill)
    db.flush()
    record_audit(db, user.username, "create", "skill", skill.id, {"name": skill.name})
    db.commit()
    return serialize_skill(skill)


@router.put("/{skill_id}", response_model=SkillResponse)
def update_skill(
    skill_id: int,
    payload: SkillUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    skill = get_object_or_404(db, Skill, skill_id)
    values = payload.model_dump(exclude_unset=True)
    if skill.is_preset and values.get("status") not in (None, "enabled", "disabled"):
        raise APIError("VALIDATION_ERROR", "预置 Skill 只能启用或禁用", 422)
    for field, value in values.items():
        setattr(skill, field, value)
    record_audit(db, user.username, "update", "skill", skill.id, {"fields": list(values)})
    db.commit()
    return serialize_skill(skill)


@router.delete("/{skill_id}", status_code=204)
def delete_skill(skill_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    skill = get_object_or_404(db, Skill, skill_id)
    if skill.is_preset:
        raise APIError("FORBIDDEN", "预置 Skill 不可删除，只能禁用", 403)
    record_audit(db, user.username, "delete", "skill", skill_id, {})
    db.delete(skill)
    db.commit()


@router.post("/scan", response_model=list[SkillResponse])
def scan_local_skills(
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    root = Path(settings.skill_scan_root)
    if not root.exists() or not root.is_dir():
        raise APIError("NOT_FOUND", "本机 Skill 目录不存在", 404)
    found: list[Skill] = []
    for path in root.rglob("SKILL.md"):
        text = path.read_text(encoding="utf-8", errors="replace")
        first_heading = next((line[2:].strip() for line in text.splitlines() if line.startswith("# ")), path.parent.name)
        existing = db.scalar(select(Skill).where(Skill.name == first_heading, Skill.source_type == "local"))
        if existing:
            existing.file_path = str(path)
            existing.content = text
            found.append(existing)
            continue
        skill = Skill(name=first_heading, description="本机扫描发现的 Skill", source_type="local", status="enabled", file_path=str(path), content=text)
        db.add(skill)
        db.flush()
        found.append(skill)
    record_audit(db, user.username, "scan", "skill", "directory", {"count": len(found)})
    db.commit()
    return [serialize_skill(item) for item in found]


@router.post("/install-url", response_model=SkillResponse, status_code=201)
def install_from_url(
    payload: SkillInstallURLRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    try:
        response = httpx.get(payload.url, timeout=settings.request_timeout_seconds)
        response.raise_for_status()
        content = response.text
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "Skill URL 下载失败", 502, str(exc)) from exc
    name = payload.name or payload.url.rstrip("/").rsplit("/", 1)[-1] or "external-skill"
    skill = Skill(
        name=name,
        description="通过 URL 安装的外部 Skill，内容仅用于审批与存储。",
        source_type="external",
        status="pending",
        requires_approval=True,
        install_url=payload.url,
        content=content,
    )
    db.add(skill)
    db.flush()
    record_audit(db, user.username, "install_url", "skill", skill.id, {"url": payload.url})
    db.commit()
    return serialize_skill(skill)


@router.post("/search")
def search_skillhub(
    payload: SkillHubSearchRequest,
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    if not settings.skillhub_base_url:
        return {"items": [], "configured": False, "message": "未配置 SkillHub 地址；请设置 AGENT_ENT_SKILLHUB_BASE_URL"}
    try:
        response = httpx.get(
            f"{settings.skillhub_base_url.rstrip('/')}/search",
            params={"query": payload.query},
            timeout=settings.request_timeout_seconds,
        )
        response.raise_for_status()
        return {"items": response.json().get("items", []), "configured": True}
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "SkillHub 搜索失败", 502, str(exc)) from exc


@router.post("/install-hub", response_model=SkillResponse, status_code=201)
def install_from_skillhub(
    payload: SkillHubInstallRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    if not settings.skillhub_base_url:
        raise APIError("VALIDATION_ERROR", "未配置 SkillHub 地址；请设置 AGENT_ENT_SKILLHUB_BASE_URL", 422)
    try:
        response = httpx.get(
            f"{settings.skillhub_base_url.rstrip('/')}/skills/{payload.skill_id}",
            timeout=settings.request_timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "SkillHub 安装失败", 502, str(exc)) from exc
    skill = Skill(
        name=data.get("name", f"skillhub-{payload.skill_id}"),
        description=data.get("description", ""),
        version=data.get("version", "1.0.0"),
        latest_version=data.get("latest_version", data.get("version", "1.0.0")),
        source_type="external",
        status="pending",
        requires_approval=True,
        install_url=data.get("url", ""),
        content=data.get("content", ""),
    )
    db.add(skill)
    db.flush()
    record_audit(db, user.username, "install_skillhub", "skill", skill.id, {"skill_id": payload.skill_id})
    db.commit()
    return serialize_skill(skill)


@router.post("/{skill_id}/approve", response_model=SkillResponse)
def approve_skill(skill_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    skill = get_object_or_404(db, Skill, skill_id)
    if not skill.requires_approval:
        raise APIError("VALIDATION_ERROR", "该 Skill 不需要审批", 422)
    if skill.status != "pending":
        raise APIError("VALIDATION_ERROR", "仅 pending 状态的 Skill 可以审批", 422)
    skill.status = "enabled"
    record_audit(db, user.username, "approve_skill", "skill", skill.id, {"name": skill.name})
    db.commit()
    return serialize_skill(skill)
