import io
import uuid
import zipfile
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings, effective_skill_scan_roots, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import Skill, User
from app.schemas import (
    Page,
    SkillCreate,
    SkillDetailResponse,
    SkillDirectoryResponse,
    SkillHubInstallRequest,
    SkillHubSearchRequest,
    SkillInstallURLRequest,
    SkillResponse,
    SkillScanResponse,
    SkillUpdate,
)
from app.security import require_admin
from app.utils import as_dict, get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/skills", tags=["skills"])


def _coerce_value(value: str) -> Any:
    value = value.strip().strip('"').strip("'")
    if value.startswith("[") and value.endswith("]"):
        return [item.strip().strip('"').strip("'") for item in value[1:-1].split(",") if item.strip()]
    if value.lower() in {"true", "false"}:
        return value.lower() == "true"
    return value


def _parse_skill_markdown(text: str) -> tuple[dict[str, Any], str]:
    """Parse the small YAML-like front matter used by Skill.md files.

    The parser intentionally supports flat scalars, arrays, and block scalars.
    Nested Skill metadata is not needed for safe display and keeping this
    parser tiny avoids trusting arbitrary YAML.
    """
    metadata: dict[str, Any] = {}
    if not text.startswith("---"):
        return metadata, text.strip()

    lines = text.splitlines()
    end = next((index for index, line in enumerate(lines[1:], start=1) if line.strip() == "---"), None)
    if end is None:
        return metadata, text.strip()

    index = 1
    while index < end:
        line = lines[index]
        index += 1
        if not line.strip() or line.lstrip().startswith(("-", "#")) or ":" not in line:
            continue
        raw_key, value = line.split(":", 1)
        key = raw_key.strip()
        value = value.strip()
        if not key:
            continue

        block_mode = value.rstrip("+-")
        if block_mode in {"|", ">"}:
            base_indent = len(raw_key) - len(raw_key.lstrip())
            block_lines: list[str] = []
            while index < end:
                candidate = lines[index]
                if not candidate.strip():
                    block_lines.append("")
                    index += 1
                    continue
                candidate_indent = len(candidate) - len(candidate.lstrip())
                if candidate_indent <= base_indent:
                    break
                block_lines.append(candidate)
                index += 1
            while block_lines and not block_lines[-1].strip():
                block_lines.pop()
            values = [item.strip() for item in block_lines if item.strip()]
            metadata[key] = "\n".join(values) if block_mode == "|" else " ".join(values)
            continue

        metadata[key] = _coerce_value(value)

    text_body = "\n".join(lines[end + 1 :]).strip()
    return metadata, text_body


def _skill_identity(path: Path, text: str, metadata: dict[str, Any]) -> tuple[str, str, str]:
    name = str(metadata.get("name") or metadata.get("slug") or path.parent.name).strip() or path.parent.name
    description = str(metadata.get("description") or "").strip()
    if not description:
        paragraph_lines: list[str] = []
        for line in _parse_skill_markdown(text)[1].splitlines():
            if line.startswith("#"):
                continue
            if not line.strip() and paragraph_lines:
                break
            if line.strip():
                paragraph_lines.append(line.strip())
        description = " ".join(paragraph_lines)[:500]
    version = str(metadata.get("version") or "1.0.0")
    return name, description, version


def _expanded_roots(settings: Settings) -> list[Path]:
    roots: list[Path] = []
    seen: set[str] = set()
    for root in effective_skill_scan_roots(settings):
        expanded = Path(root).expanduser().resolve()
        key = str(expanded)
        if key not in seen:
            seen.add(key)
            roots.append(expanded)
    return roots


def _source_info(path: Path, settings: Settings) -> tuple[str, str]:
    upload_root = Path(settings.upload_dir).expanduser().resolve() / "skills"
    try:
        return str(upload_root), str(path.parent.relative_to(upload_root))
    except ValueError:
        pass
    for root in _expanded_roots(settings):
        try:
            relative = path.parent.relative_to(root)
        except ValueError:
            continue
        return str(root), str(relative)
    return "", path.parent.name


def serialize_skill(skill: Skill, settings: Settings | None = None) -> SkillResponse:
    data = as_dict(skill)
    source_dir = relative_dir = ""
    if skill.file_path:
        path = Path(skill.file_path)
        source_dir, relative_dir = _source_info(path, settings or get_settings())
    data.update(
        {
            "source_dir": source_dir,
            "relative_dir": relative_dir,
            "upgrade_available": skill.latest_version != skill.version,
        }
    )
    return SkillResponse.model_validate(data)


def _directory_rows(db: Session, settings: Settings, persist: bool) -> tuple[list[SkillDirectoryResponse], list[Skill], list[Skill]]:
    directories: list[SkillDirectoryResponse] = []
    seen: set[str] = set()
    accepted_skills: list[Skill] = []
    roots = _expanded_roots(settings)

    for root in roots:
        discovered = accepted = 0
        if not root.exists() or not root.is_dir():
            directories.append(SkillDirectoryResponse(path=str(root), exists=False, discovered=0, accepted=0))
            continue
        paths = sorted(root.rglob("SKILL.md"), key=lambda item: str(item).lower())
        for path in paths:
            discovered += 1
            try:
                text = path.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            metadata, _body = _parse_skill_markdown(text)
            name, description, version = _skill_identity(path, text, metadata)
            key = name.casefold()
            if key in seen:
                continue
            seen.add(key)
            accepted += 1
            if not persist:
                continue
            existing = db.scalar(select(Skill).where(Skill.name == name))
            if existing is not None and existing.source_type != "local":
                continue
            if existing is None:
                existing = Skill(name=name, source_type="local", status="enabled")
                db.add(existing)
            existing.description = description
            existing.version = version
            existing.latest_version = version
            existing.source_type = "local"
            existing.status = "enabled"
            existing.requires_approval = False
            existing.file_path = str(path)
            existing.content = text
            accepted_skills.append(existing)
        directories.append(SkillDirectoryResponse(path=str(root), exists=True, discovered=discovered, accepted=accepted))

    if persist and accepted_skills:
        db.flush()
    local_skills = list(db.scalars(select(Skill).where(Skill.source_type == "local")).all())
    return directories, accepted_skills, local_skills


@router.get("", response_model=Page[SkillResponse])
def list_skills(
    source_type: str | None = None,
    status: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    query = db.query(Skill)
    if source_type:
        query = query.where(Skill.source_type == source_type)
    if status:
        query = query.where(Skill.status == status)
    if keyword:
        query = query.where(
            or_(
                Skill.name.ilike(f"%{keyword}%"),
                Skill.description.ilike(f"%{keyword}%"),
                Skill.file_path.ilike(f"%{keyword}%"),
            )
        )
    return page_response(paginate(query, page, page_size), lambda item: serialize_skill(item, settings))


@router.get("/directories", response_model=SkillScanResponse)
def skill_directories(
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    directories, _accepted, local_skills = _directory_rows(db, settings, persist=False)
    return SkillScanResponse(
        directories=directories,
        total=sum(item.accepted for item in directories),
        existing_directories=sum(1 for item in directories if item.exists),
        skills=[serialize_skill(item, settings) for item in local_skills],
    )


@router.post("/scan", response_model=SkillScanResponse)
def scan_local_skills(
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    directories, accepted, local_skills = _directory_rows(db, settings, persist=True)
    record_audit(
        db,
        user.username,
        "scan",
        "skill",
        "directories",
        {"count": len(accepted), "directories": [item.model_dump() for item in directories]},
    )
    db.commit()
    return SkillScanResponse(
        directories=directories,
        total=sum(item.accepted for item in directories),
        existing_directories=sum(1 for item in directories if item.exists),
        skills=[serialize_skill(item, settings) for item in local_skills],
    )


@router.post("/upload", response_model=SkillResponse, status_code=201)
async def upload_skill(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    """Upload a SKILL.md file or a ZIP package containing exactly one SKILL.md."""
    filename = Path(file.filename or "SKILL.md").name
    suffix = Path(filename).suffix.lower()
    if suffix not in {".md", ".zip"}:
        raise APIError("VALIDATION_ERROR", "仅支持上传 SKILL.md 或包含 SKILL.md 的 ZIP 包", 422)

    data = await file.read()
    if not data:
        raise APIError("VALIDATION_ERROR", "上传文件为空", 422)
    if len(data) > 10 * 1024 * 1024:
        raise APIError("VALIDATION_ERROR", "上传文件不能超过 10MB", 422)

    root = Path(settings.upload_dir).expanduser().resolve() / "skills" / uuid.uuid4().hex
    root.mkdir(parents=True, exist_ok=True)

    if suffix == ".md":
        skill_md_path = root / "SKILL.md"
        skill_md_path.write_bytes(data)
    else:
        try:
            archive = zipfile.ZipFile(io.BytesIO(data))
            infos = [info for info in archive.infolist() if not info.is_dir()]
            if len(infos) > 500 or sum(info.file_size for info in infos) > 50 * 1024 * 1024:
                raise APIError("VALIDATION_ERROR", "ZIP 包文件数量或解压后大小超限", 422)
            entries = [Path(info.filename) for info in infos]
            if any(entry.is_absolute() or ".." in entry.parts for entry in entries):
                raise APIError("VALIDATION_ERROR", "ZIP 包包含非法路径", 422)
            skill_md_entries = [entry for entry in entries if entry.name == "SKILL.md"]
            if len(skill_md_entries) != 1:
                raise APIError("VALIDATION_ERROR", "ZIP 包必须且只能包含一个 SKILL.md", 422)
            for info, entry in zip(infos, entries, strict=True):
                destination = root / entry
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(archive.read(info))
            skill_md_path = root / skill_md_entries[0]
        except APIError:
            raise
        except Exception as exc:
            raise APIError("VALIDATION_ERROR", "ZIP 包解析失败", 422, type(exc).__name__) from exc

    content = skill_md_path.read_text(encoding="utf-8", errors="replace")
    metadata, _body = _parse_skill_markdown(content)
    name, description, version = _skill_identity(skill_md_path, content, metadata)
    fallback_name = filename.removesuffix(suffix) or "uploaded-skill"
    if not str(metadata.get("name") or "").strip():
        name = fallback_name

    existing = db.scalar(select(Skill).where(Skill.name == name))
    if existing is not None and existing.source_type not in {"uploaded", "local"}:
        raise APIError("VALIDATION_ERROR", f"已存在同名 Skill：{name}", 422)
    if existing is None:
        existing = Skill(name=name, source_type="uploaded")
        db.add(existing)

    existing.description = description
    existing.version = version
    existing.latest_version = version
    existing.source_type = "uploaded"
    existing.status = "pending"
    existing.requires_approval = True
    existing.install_url = ""
    existing.file_path = str(skill_md_path)
    existing.content = content
    db.flush()
    record_audit(db, user.username, "upload_skill", "skill", existing.id, {"name": name, "filename": filename})
    db.commit()
    return serialize_skill(existing, settings)


@router.get("/{skill_id}", response_model=SkillDetailResponse)
def get_skill(
    skill_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    skill = get_object_or_404(db, Skill, skill_id)
    base = serialize_skill(skill, settings).model_dump()
    path = Path(skill.file_path) if skill.file_path else None
    metadata, _body = _parse_skill_markdown(skill.content)
    if "allowed-tools" in metadata and "allowedTools" not in metadata:
        metadata["allowedTools"] = metadata.pop("allowed-tools")
    files: list[dict[str, Any]] = []
    size = 0
    if path is not None and path.exists() and path.parent.is_dir():
        for item in sorted(path.parent.rglob("*")):
            if not item.is_file():
                continue
            try:
                item_size = item.stat().st_size
            except OSError:
                continue
            size += item_size
            files.append({"path": str(item.relative_to(path.parent)), "size": item_size})
            if len(files) >= 200:
                break
    if not size and path is not None and path.exists():
        size = path.stat().st_size
    return SkillDetailResponse(**base, skill_md=skill.content, metadata=metadata, size=size, files=files)


@router.post("", response_model=SkillResponse, status_code=201)
def create_skill(
    payload: SkillCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    if payload.source_type == "preset":
        raise APIError("FORBIDDEN", "预置 Skill 只能由系统初始化", 403)
    skill = Skill(**payload.model_dump())
    if skill.source_type in {"external", "uploaded"}:
        skill.status = "pending"
        skill.requires_approval = True
    db.add(skill)
    db.flush()
    record_audit(db, user.username, "create", "skill", skill.id, {"name": skill.name})
    db.commit()
    return serialize_skill(skill, settings)


@router.put("/{skill_id}", response_model=SkillResponse)
def update_skill(
    skill_id: int,
    payload: SkillUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    skill = get_object_or_404(db, Skill, skill_id)
    values = payload.model_dump(exclude_unset=True)
    if skill.is_preset and values.get("status") not in (None, "enabled", "disabled"):
        raise APIError("VALIDATION_ERROR", "预置 Skill 只能启用或禁用", 422)
    for field, value in values.items():
        setattr(skill, field, value)
    record_audit(db, user.username, "update", "skill", skill.id, {"fields": list(values)})
    db.commit()
    return serialize_skill(skill, settings)


@router.delete("/{skill_id}", status_code=204)
def delete_skill(skill_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    skill = get_object_or_404(db, Skill, skill_id)
    if skill.is_preset:
        raise APIError("FORBIDDEN", "预置 Skill 不可删除，只能禁用", 403)
    record_audit(db, user.username, "delete", "skill", skill_id, {})
    db.delete(skill)
    db.commit()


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
    return serialize_skill(skill, settings)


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
    return serialize_skill(skill, settings)


def _review_skill(skill_id: int, db: Session, user: User, approved: bool) -> Skill:
    skill = get_object_or_404(db, Skill, skill_id)
    if not skill.requires_approval:
        raise APIError("VALIDATION_ERROR", "该 Skill 不需要审批", 422)
    if skill.status != "pending":
        raise APIError("VALIDATION_ERROR", "仅 pending 状态的 Skill 可以审批", 422)
    skill.status = "enabled" if approved else "disabled"
    record_audit(db, user.username, "approve_skill" if approved else "reject_skill", "skill", skill.id, {"name": skill.name})
    db.commit()
    return skill


@router.post("/{skill_id}/approve", response_model=SkillResponse)
def approve_skill(
    skill_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    return serialize_skill(_review_skill(skill_id, db, user, True), settings)


@router.post("/{skill_id}/reject", response_model=SkillResponse)
def reject_skill(
    skill_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    return serialize_skill(_review_skill(skill_id, db, user, False), settings)
