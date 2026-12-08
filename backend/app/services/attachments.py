"""Copy chat attachments into the agent workspace so tools can read them."""
from __future__ import annotations

import shutil
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.logging_setup import get_logger
from app.models import Message

logger = get_logger("attachments")


def agent_workspace(agent_id: str) -> Path:
    path = settings.workspaces_dir / agent_id
    path.mkdir(parents=True, exist_ok=True)
    return path


def _copy_one(agent_id: str, att: dict) -> str | None:
    url = (att or {}).get("url", "")
    if not url.startswith("/uploads/"):
        return None
    rel = url[len("/uploads/"):]
    src = (settings.upload_dir / rel).resolve()
    upload_root = settings.upload_dir.resolve()
    if not str(src).startswith(str(upload_root)) or not src.is_file():
        logger.warning("skip invalid attachment %s", url)
        return None
    filename = att.get("filename") or src.name
    dest_dir = agent_workspace(agent_id) / "attachments"
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / Path(filename).name
    if not dest.exists() or dest.stat().st_size != src.stat().st_size:
        shutil.copy2(src, dest)
    return f"attachments/{dest.name}"


def materialize_message_attachments(agent_id: str, attachments: list[dict]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for att in attachments or []:
        rel = _copy_one(agent_id, att)
        if rel:
            mapping[att.get("url", "")] = rel
    return mapping


def materialize_session_attachments(db: Session, session_id: str, agent_id: str) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for m in db.execute(select(Message).where(Message.session_id == session_id)).scalars():
        mapping.update(materialize_message_attachments(agent_id, m.attachments or []))
    return mapping
