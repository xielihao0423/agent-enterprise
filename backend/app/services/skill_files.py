"""Render platform skills to managed SKILL.md directories."""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AgentSkillBinding, Skill


def normalize_skill_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9-]", "-", (name or "").lower()).strip("-")
    slug = re.sub(r"-{2,}", "-", slug)
    if not (2 <= len(slug) <= 64):
        raise ValueError("技能名称不合法")
    return slug


def skill_code(skill: Skill) -> str:
    if skill.source.startswith("preset:"):
        return skill.source.split(":", 1)[1]
    if skill.source.startswith("url:"):
        return normalize_skill_name(skill.name)
    return "skill-" + skill.id[:8]


def render_skill_md(skill: Skill) -> str:
    name = skill_code(skill)
    desc = (skill.description or skill.name).replace("\n", " ")
    body = skill.instructions or f"# {skill.name}\n\n{skill.description}"
    return f"---\nname: {name}\ndescription: {desc}\n---\n\n# {skill.name}\n\n{skill.description}\n\n## 使用说明\n\n{body}\n"


def _library_root() -> Path:
    root = settings.skills_dir / "library"
    root.mkdir(parents=True, exist_ok=True)
    return root


def write_skill_dir(skill: Skill) -> Path:
    root = _library_root().resolve()
    code = skill_code(skill)
    target = root / code
    if not str(target.resolve()).startswith(str(root)):
        raise ValueError("技能目录越界")
    target.mkdir(parents=True, exist_ok=True)
    content = render_skill_md(skill)
    fd, tmp = tempfile.mkstemp(dir=target, prefix=".SKILL-", suffix=".md")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(content)
    os.replace(tmp, target / "SKILL.md")
    return target


def agent_skill_dirs(db: Session, agent_id: str) -> list[tuple[str, Path]]:
    rows = db.execute(
        select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent_id, AgentSkillBinding.enabled == True)  # noqa: E712
    ).scalars().all()
    out: list[tuple[str, Path]] = []
    for b in rows:
        skill = db.get(Skill, b.skill_id)
        if not skill:
            continue
        if skill.source.startswith("dir:"):
            path = Path(skill.source[4:])
            if (path / "SKILL.md").is_file():
                out.append((skill.name, path))
            continue
        try:
            out.append((skill.name, write_skill_dir(skill)))
        except Exception:  # noqa: BLE001
            continue
    return out
