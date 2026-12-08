"""Audit log writing."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.logging_setup import get_logger
from app.models import AuditLog

logger = get_logger("audit")


def record(db: Session, *, operator: str, action: str, target_type: str = "", target_id: str = "", detail: dict | None = None) -> None:
    try:
        db.add(AuditLog(operator=operator or "", action=action, target_type=target_type or "",
                        target_id=str(target_id or ""), detail=detail or {}))
        db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("audit write failed: %s", exc)
        db.rollback()
