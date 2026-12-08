"""Scan local skill library directories and validate SKILL.md files."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from app.config import settings
from app.logging_setup import get_logger

logger = get_logger("skills")

_NAME_RE = re.compile(r"^([a-z0-9]+(-[a-z0-9]+)*|[a-z0-9]+(_[a-z0-9]+)*)$")


@dataclass
class LibrarySkill:
    name: str
    description: str
    path: str
    loadable: bool
    reason: str = ""
    files: list[str] = field(default_factory=list)


def library_roots() -> list[Path]:
    roots: list[Path] = []
    if settings.EXTERNAL_SKILL_DIRS:
        roots.extend(Path(p.strip()).expanduser() for p in settings.EXTERNAL_SKILL_DIRS.split(",") if p.strip())
    roots.extend(Path(p.strip()).expanduser() for p in settings.SKILL_LIBRARY_DIRS.split(",") if p.strip())
    return [r for r in roots if r.is_dir()]


def _parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    meta = {}
    for line in text[3:end].strip().splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip()
    return meta


def load_skill(path: Path) -> LibrarySkill | None:
    md = path / "SKILL.md"
    if not md.is_file():
        md = path / "skill.md"
    if not md.is_file():
        return None
    try:
        if md.stat().st_size > settings.EXTERNAL_SKILL_MAX_SKILL_MD_BYTES:
            return LibrarySkill(name=path.name, description="", path=str(path), loadable=False, reason="SKILL.md 过大")
        text = md.read_text(encoding="utf-8")
        if "\x00" in text:
            return LibrarySkill(name=path.name, description="", path=str(path), loadable=False, reason="含非法字符")
        meta = _parse_frontmatter(text)
        name = meta.get("name", "")
        if not _NAME_RE.match(name):
            return LibrarySkill(name=path.name, description=meta.get("description", ""), path=str(path),
                                loadable=False, reason="frontmatter name 不合法")
        if name != path.name:
            return LibrarySkill(name=name, description=meta.get("description", ""), path=str(path),
                                loadable=False, reason="name 与目录名不一致")
        desc = meta.get("description", "")
        if not desc or len(desc) > 1024:
            return LibrarySkill(name=name, description=desc, path=str(path), loadable=False, reason="description 缺失或过长")
        files = [str(p.relative_to(path)) for p in path.rglob("*") if p.is_file()]
        if len(files) > settings.EXTERNAL_SKILL_MAX_FILES:
            return LibrarySkill(name=name, description=desc, path=str(path), loadable=False, reason="文件数超限")
        return LibrarySkill(name=name, description=desc, path=str(path), loadable=True, files=files)
    except Exception as exc:  # noqa: BLE001
        return LibrarySkill(name=path.name, description="", path=str(path), loadable=False, reason=str(exc)[:100])


def scan_library() -> dict:
    skills: dict[str, LibrarySkill] = {}
    roots = library_roots()
    for root in roots:
        for child in sorted(root.iterdir()):
            if not child.is_dir():
                continue
            candidates = [child]
            try:
                for sub in child.iterdir():
                    if sub.is_dir():
                        candidates.append(sub)
            except OSError:
                continue
            for cand in candidates:
                sk = load_skill(cand)
                if sk and sk.name not in skills:
                    skills[sk.name] = sk
    return {"roots": [str(r) for r in roots], "skills": [vars(s) for s in skills.values()]}


def get_library_skill(abs_path: str) -> LibrarySkill | None:
    p = Path(abs_path).resolve()
    for root in library_roots():
        try:
            rel = p.relative_to(root.resolve())
        except ValueError:
            continue
        if len(rel.parts) > 2:
            return None
        if p.is_symlink():
            return None
        return load_skill(p)
    return None
