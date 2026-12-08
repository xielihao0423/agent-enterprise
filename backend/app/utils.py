import hashlib
import json
import math
import re
from typing import Any

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.errors import APIError


def get_object_or_404(db: Session, model, object_id: int, message: str | None = None):
    obj = db.get(model, object_id)
    if obj is None:
        raise APIError("NOT_FOUND", message or f"{model.__name__} 不存在", 404)
    return obj


def paginate(query, page: int, page_size: int):
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    total = query.count()
    items = query.offset((page - 1) * page_size).limit(page_size).all()
    return {
        "items": items,
        "page": page,
        "page_size": page_size,
        "total": total,
        "pages": math.ceil(total / page_size) if total else 0,
    }


def as_dict(obj, *, exclude: set[str] | None = None) -> dict[str, Any]:
    exclude = exclude or set()
    result = {}
    for column in obj.__table__.columns:
        if column.name in exclude:
            continue
        value = getattr(obj, column.name)
        if hasattr(value, "isoformat"):
            result[column.name] = value.isoformat()
        else:
            result[column.name] = value
    return result


def page_response(result: dict[str, Any], serializer=None) -> dict[str, Any]:
    serialize = serializer or as_dict
    return {**result, "items": [serialize(item) for item in result["items"]]}


def record_audit(db: Session, actor: str, action: str, object_type: str, object_id: Any, detail: dict[str, Any] | None = None) -> None:
    # Imported here to avoid a circular import at module load.
    from app.models import AuditLog

    db.add(AuditLog(actor=actor, action=action, object_type=object_type, object_id=str(object_id), detail=detail or {}))


def canonical_json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def local_hash_vector(text: str, dimensions: int = 256) -> list[float]:
    """Deterministic feature hashing used when no embedding API is configured."""
    vector = [0.0] * dimensions
    tokens = re.findall(r"\w+", text.lower())
    for token in tokens:
        digest = hashlib.sha256(token.encode()).digest()
        index = int.from_bytes(digest[:4], "little") % dimensions
        sign = 1 if digest[4] & 1 else -1
        vector[index] += sign
    norm = math.sqrt(sum(value * value for value in vector)) or 1.0
    return [round(value / norm, 8) for value in vector]


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right:
        return 0.0
    size = min(len(left), len(right))
    dot = sum(a * b for a, b in zip(left[:size], right[:size], strict=False))
    left_norm = math.sqrt(sum(a * a for a in left[:size])) or 1.0
    right_norm = math.sqrt(sum(b * b for b in right[:size])) or 1.0
    return dot / (left_norm * right_norm)


def keyword_score(query: str, content: str) -> float:
    query_tokens = set(re.findall(r"\w+", query.lower()))
    content_tokens = set(re.findall(r"\w+", content.lower()))
    if not query_tokens:
        return 0.0
    return len(query_tokens & content_tokens) / len(query_tokens)


def count(db: Session, model, **filters) -> int:
    return db.scalar(select_count(model, filters))


def select_count(model, filters: dict[str, Any]):
    from sqlalchemy import select

    stmt = select(func.count()).select_from(model)
    for key, value in filters.items():
        stmt = stmt.where(getattr(model, key) == value)
    return stmt
