"""Build tool functions for knowledge base retrieval (veadk path)."""
from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.services import rag


def build_knowledge_tools(db: Session, agent_id: str, collector: list[dict]) -> list[Callable[..., dict]]:
    scopes = rag.agent_scopes(db, agent_id)
    if not scopes:
        return []

    def search_knowledge_base(query: str, top_k: int = 3, kb_name: str = "") -> dict:
        """Search the bound knowledge bases for content relevant to the query.

        Args:
            query: the user question or keywords to search.
            top_k: maximum number of chunks to return (1-10).
            kb_name: optional knowledge base name to restrict the search.

        Returns:
            dict with query/count/hits/below_threshold/message (and diagnostics when empty).
        """
        started = time.monotonic()
        entry = {"name": "search_knowledge_base", "arguments": {"query": query, "top_k": top_k, "kb_name": kb_name},
                 "status": "success", "hits": 0, "duration_ms": 0, "error": "", "sources": [],
                 "started_at": datetime.now(UTC).isoformat()}
        collector.append(entry)
        try:
            use_scopes = scopes
            if kb_name:
                from sqlalchemy import select
                from app.models import KnowledgeBase
                kbs = {k.name: k.id for k in db.execute(select(KnowledgeBase)).scalars()}
                if kb_name in kbs:
                    use_scopes = [rag.RetrievalScope(kb_id=kbs[kb_name], top_k=top_k,
                                                     threshold=s.threshold) for s in scopes if s.kb_id == kbs[kb_name]] or scopes
                else:
                    return {"query": query, "count": 0, "hits": [], "message": f"未找到名为 {kb_name} 的知识库"}
            for s in use_scopes:
                s.top_k = min(int(top_k or s.top_k), 10)
            result = rag.search_with_diagnostics(db, use_scopes, query)
            hits = result["hits"]
            entry["hits"] = len(hits)
            entry["sources"] = [{"filename": h["filename"], "kb_name": h["kb_name"], "score": h["score"]} for h in hits]
            payload = {"query": query, "count": len(hits), "hits": hits, "below_threshold": False,
                       "message": "检索完成" if hits else "知识库未命中相关内容"}
            if not hits:
                payload["below_threshold"] = result["diagnostics"].get("below_threshold", False)
                payload["diagnostics"] = result["diagnostics"]
            return payload
        except Exception as exc:  # noqa: BLE001
            entry["status"] = "error"
            entry["error"] = str(exc)[:300]
            return {"error": str(exc)}
        finally:
            entry["duration_ms"] = int((time.monotonic() - started) * 1000)

    return [search_knowledge_base]
