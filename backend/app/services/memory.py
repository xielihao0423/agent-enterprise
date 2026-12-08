"""Long-term memory: three scopes, relevance injection, auto write."""
from __future__ import annotations

import re

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import settings
from app.logging_setup import get_logger
from app.models import MemoryConfig, MemoryEntry

logger = get_logger("memory")

_STOP = {"什么", "怎么", "可以", "是否", "哪些", "现在", "这个", "如何", "请问", "一下", "我们", "你们"}
_RULE = re.compile(r"(我是|我叫|我的|我在|我负责|我们|本人|偏好|喜欢|不喜欢|习惯|记住|记得|部门|职位|邮箱|电话)")


def get_or_create_config(db: Session, agent_id: str) -> MemoryConfig:
    cfg = db.execute(select(MemoryConfig).where(MemoryConfig.agent_id == agent_id)).scalar_one_or_none()
    if not cfg:
        cfg = MemoryConfig(agent_id=agent_id)
        db.add(cfg)
        db.commit()
        db.refresh(cfg)
    return cfg


def _terms(text: str) -> set[str]:
    terms = set()
    for word in re.findall(r"[a-zA-Z0-9]{2,}", text or ""):
        terms.add(word.lower())
    cjk = re.findall(r"[\u4e00-\u9fff]+", text or "")
    for seg in cjk:
        if len(seg) == 1:
            terms.add(seg)
        for i in range(len(seg) - 1):
            bg = seg[i:i + 2]
            if bg not in _STOP:
                terms.add(bg)
    return terms


def build_context(db: Session, *, agent_id: str, user_id: str, session_id: str, query: str) -> str:
    cfg = get_or_create_config(db, agent_id)
    scopes = []
    stmt = select(MemoryEntry).where(MemoryEntry.agent_id == agent_id)
    if cfg.user_scope_enabled:
        scopes.append((MemoryEntry.scope == "user") & (MemoryEntry.user_id == user_id))
    if cfg.session_scope_enabled and session_id:
        scopes.append((MemoryEntry.scope == "session") & (MemoryEntry.session_id == session_id))
    if cfg.agent_scope_enabled:
        scopes.append(MemoryEntry.scope == "agent")
    if not scopes:
        return ""
    from sqlalchemy import or_
    entries = db.execute(stmt.where(or_(*scopes)).order_by(MemoryEntry.created_at.desc()).limit(200)).scalars().all()
    if not entries:
        return ""
    q_terms = _terms(query)
    scored = []
    for e in entries:
        e_terms = _terms(e.content)
        score = len(q_terms & e_terms) / len(q_terms) if q_terms else 0.0
        scored.append((score, e))
    scored.sort(key=lambda x: (x[0], x[1].created_at), reverse=True)
    picked = [e for _, e in scored[: settings.MEMORY_RETRIEVAL_LIMIT]]
    if not picked:
        return ""
    lines = "\n".join(f"- {e.content}" for e in picked)
    return f"## 长期记忆\n以下为已知的用户相关信息，可直接使用，不要重复询问：\n{lines}"


def _extract_by_rules(text: str) -> list[str]:
    out = []
    for sent in re.split(r"[。！？\n；;]", text or ""):
        sent = sent.strip()
        if 4 <= len(sent) <= 200 and _RULE.search(sent):
            out.append(sent)
        if len(out) >= 3:
            break
    return out


def auto_write(db: Session, *, agent_id: str, user_id: str, session_id: str, user_text: str, assistant_text: str) -> None:
    cfg = get_or_create_config(db, agent_id)
    if cfg.write_strategy != "auto" or not settings.MEMORY_AUTO_WRITE:
        return
    facts = _extract_by_rules(user_text)
    if not facts:
        return
    main_scope = "user" if cfg.user_scope_enabled else ("agent" if cfg.agent_scope_enabled else "")
    try:
        if main_scope:
            target_user = user_id if main_scope == "user" else ""
            for fact in facts:
                exists = db.execute(
                    select(MemoryEntry).where(MemoryEntry.agent_id == agent_id, MemoryEntry.scope == main_scope,
                                              MemoryEntry.user_id == target_user, MemoryEntry.content == fact)
                ).scalar_one_or_none()
                if not exists:
                    db.add(MemoryEntry(agent_id=agent_id, scope=main_scope, user_id=target_user,
                                       session_id=session_id if main_scope == "session" else "", content=fact, source="auto"))
        if cfg.session_scope_enabled and session_id:
            for fact in facts:
                exists = db.execute(
                    select(MemoryEntry).where(MemoryEntry.agent_id == agent_id, MemoryEntry.scope == "session",
                                              MemoryEntry.session_id == session_id, MemoryEntry.content == fact)
                ).scalar_one_or_none()
                if not exists:
                    db.add(MemoryEntry(agent_id=agent_id, scope="session", session_id=session_id, content=fact, source="auto"))
        db.commit()
    except Exception as exc:  # noqa: BLE001
        logger.warning("auto memory write failed: %s", exc)
        db.rollback()


def delete_by_scope(db: Session, agent_id: str, scope: str) -> int:
    res = db.execute(delete(MemoryEntry).where(MemoryEntry.agent_id == agent_id, MemoryEntry.scope == scope))
    db.commit()
    return res.rowcount or 0
