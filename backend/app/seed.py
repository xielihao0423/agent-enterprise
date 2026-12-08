"""Initial admin, builtin skills, and preset skills."""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal
from app.logging_setup import get_logger
from app.models import Skill, User
from app.security import hash_password
from app.services.skill_presets import PRESETS

logger = get_logger("seed")

BUILTIN_SKILLS = [
    ("doc-summary", "文档摘要", "对长文档生成结构化摘要。", "按背景/结论/待办输出摘要。"),
    ("faq-answer", "FAQ 问答", "基于常见问题给出标准答复。", "优先引用已知 FAQ，不确定时明确说明。"),
    ("translate", "翻译助手", "中英互译并保持术语一致。", "只输出译文，保持术语一致。"),
]


def seed() -> None:
    db: Session = SessionLocal()
    try:
        if not db.execute(select(User).limit(1)).first():
            db.add(User(username=settings.ADMIN_USERNAME, password_hash=hash_password(settings.ADMIN_PASSWORD),
                        display_name=settings.ADMIN_DISPLAY_NAME, is_admin=True))
            logger.info("created default admin user %s", settings.ADMIN_USERNAME)

        existing = {s.name for s in db.execute(select(Skill)).scalars()}
        if not existing:
            for name, desc, short, instr in BUILTIN_SKILLS:
                db.add(Skill(name=name, description=f"{short}{desc}", version="1.0.0", source="builtin", instructions=instr))

        for slug, preset in PRESETS.items():
            if slug not in existing:
                db.add(Skill(name=slug, description=preset["description"], version="1.0.0",
                             source=f"preset:{slug}", instructions=preset["instructions"]))
        db.commit()
    finally:
        db.close()
