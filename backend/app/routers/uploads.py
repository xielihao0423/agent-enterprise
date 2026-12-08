from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, UploadFile

from app.config import settings
from app.deps import get_current_user
from app.errors import PARAM_ERROR, ApiError, ok

router = APIRouter(tags=["uploads"])

BLOCKED = {".exe", ".sh", ".bat", ".cmd", ".app", ".dmg"}


@router.post("/uploads")
def upload(file: UploadFile = File(...), user=Depends(get_current_user)):
    name = Path(file.filename or "file").name
    if Path(name).suffix.lower() in BLOCKED:
        raise ApiError(PARAM_ERROR, "不允许上传该类型文件")
    raw = file.file.read()
    if not raw:
        raise ApiError(PARAM_ERROR, "不能上传空文件")
    if len(raw) > settings.MAX_UPLOAD_MB * 1024 * 1024:
        raise ApiError(PARAM_ERROR, "文件超过大小限制")
    chat_dir = settings.upload_dir / "chat"
    chat_dir.mkdir(parents=True, exist_ok=True)
    stored = f"{uuid.uuid4().hex[:12]}_{name}"
    (chat_dir / stored).write_bytes(raw)
    return ok({"filename": name, "size": len(raw), "url": f"/uploads/chat/{stored}", "uploaded_by": user.username},
              "文件已上传")
