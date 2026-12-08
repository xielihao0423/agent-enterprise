import time

import httpx
from fastapi import APIRouter, Depends
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.errors import APIError
from app.models import AgentModelBinding, KnowledgeBase, ModelConfig, User
from app.schemas import (
    ModelConfigCreate,
    ModelConfigResponse,
    ModelConfigUpdate,
    ModelTestResponse,
    Page,
)
from app.security import current_user, decrypt_secret, encrypt_secret, require_admin
from app.services import _embedding_endpoint, serialize_model
from app.utils import get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/models", tags=["models"])


def _chat_endpoint(model: ModelConfig) -> str:
    base = model.base_url.rstrip("/")
    if not base:
        base = "https://api.openai.com/v1" if model.provider == "OpenAI" else "https://ark.cn.volces.com/api/v3"
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _call_model(settings: Settings, model: ModelConfig, payload: dict) -> ModelTestResponse:
    api_key = decrypt_secret(model.api_key_encrypted, settings.encryption_key)
    started = time.perf_counter()
    try:
        response = httpx.post(
            _chat_endpoint(model),
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=settings.request_timeout_seconds,
        )
        latency = int((time.perf_counter() - started) * 1000)
        response.raise_for_status()
        return ModelTestResponse(success=True, latency_ms=latency)
    except httpx.HTTPStatusError as exc:
        detail = f"HTTP {exc.response.status_code} {exc.response.reason_phrase}"
        raise APIError("CONNECTION_FAILED", "模型连接失败", 502, detail) from exc
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "模型连接失败", 502, str(exc)) from exc


@router.get("", response_model=Page[ModelConfigResponse])
def list_models(
    provider: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 20,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    query = db.query(ModelConfig)
    if provider:
        query = query.where(ModelConfig.provider == provider)
    if keyword:
        query = query.where(or_(ModelConfig.name.ilike(f"%{keyword}%"), ModelConfig.model_name.ilike(f"%{keyword}%")))
    result = paginate(query, page, page_size)
    return page_response(result, lambda item: serialize_model(item, settings.encryption_key))


@router.post("", response_model=ModelConfigResponse, status_code=201)
def create_model(
    payload: ModelConfigCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    model = ModelConfig(
        provider=payload.provider,
        name=payload.name,
        model_name=payload.model_name,
        api_key_encrypted=encrypt_secret(payload.api_key, settings.encryption_key),
        base_url=payload.base_url,
        embedding_model=payload.embedding_model,
        status="untested",
    )
    db.add(model)
    db.flush()
    record_audit(db, user.username, "create", "model", model.id, {"provider": model.provider, "name": model.name})
    db.commit()
    return ModelConfigResponse.model_validate(serialize_model(model, settings.encryption_key))


@router.put("/{model_id}", response_model=ModelConfigResponse)
def update_model(
    model_id: int,
    payload: ModelConfigUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    model = get_object_or_404(db, ModelConfig, model_id)
    values = payload.model_dump(exclude_unset=True)
    api_key = values.pop("api_key", None)
    if api_key:
        model.api_key_encrypted = encrypt_secret(api_key, settings.encryption_key)
    if not model.embedding_model and "embedding_model" not in values:
        raise APIError("VALIDATION_ERROR", "Embedding 模型为必填，请独立配置", 422)
    for field, value in values.items():
        setattr(model, field, value)
    record_audit(db, user.username, "update", "model", model.id, {"fields": list(values)})
    db.commit()
    return ModelConfigResponse.model_validate(serialize_model(model, settings.encryption_key))


@router.delete("/{model_id}", status_code=204)
def delete_model(model_id: int, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    model = get_object_or_404(db, ModelConfig, model_id)
    agent_bindings = db.scalars(select(AgentModelBinding).where(AgentModelBinding.model_id == model_id)).all()
    if agent_bindings:
        agents = [binding.agent.name for binding in agent_bindings if binding.agent is not None]
        raise APIError(
            "VALIDATION_ERROR",
            "模型已被 Agent 绑定，无法删除",
            422,
            f"关联 Agent：{', '.join(agents)}；请先解绑或更换模型",
        )
    knowledge_bases = db.scalars(select(KnowledgeBase).where(KnowledgeBase.embedding_model_id == model_id)).all()
    if knowledge_bases:
        names = [item.name for item in knowledge_bases]
        raise APIError(
            "VALIDATION_ERROR",
            "模型已被知识库 Embedding 配置引用，无法删除",
            422,
            f"关联知识库：{', '.join(names)}；请先更换 Embedding 模型",
        )
    record_audit(db, user.username, "delete", "model", model_id, {"name": model.name})
    db.delete(model)
    db.commit()


@router.post("/{model_id}/test", response_model=ModelTestResponse)
def test_model(
    model_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    model = get_object_or_404(db, ModelConfig, model_id)
    result = _call_model(
        settings,
        model,
        {
            "model": model.model_name,
            "messages": [{"role": "user", "content": "ping"}],
            "max_tokens": 8,
        },
    )
    model.status = "active"
    db.commit()
    return result


@router.post("/{model_id}/test-embedding", response_model=ModelTestResponse)
def test_embedding(
    model_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    model = get_object_or_404(db, ModelConfig, model_id)
    api_key = decrypt_secret(model.api_key_encrypted, settings.encryption_key)
    started = time.perf_counter()
    try:
        response = httpx.post(
            _embedding_endpoint(model),
            headers={"Authorization": f"Bearer {api_key}"},
            json={"model": model.embedding_model, "input": ["ping"]},
            timeout=settings.request_timeout_seconds,
        )
        latency = int((time.perf_counter() - started) * 1000)
        response.raise_for_status()
        return ModelTestResponse(success=True, latency_ms=latency)
    except httpx.HTTPStatusError as exc:
        detail = f"HTTP {exc.response.status_code} {exc.response.reason_phrase}"
        raise APIError("CONNECTION_FAILED", "Embedding 测试失败", 502, detail) from exc
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "Embedding 测试失败", 502, str(exc)) from exc
