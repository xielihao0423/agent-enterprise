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
from app.security import require_admin, decrypt_secret, encrypt_secret
from app.services import (
    CAPABILITY_EMBEDDING,
    CAPABILITY_LLM,
    _embedding_endpoint,
    capability_flags,
    capabilities_list,
    serialize_model,
)
from app.utils import get_object_or_404, page_response, paginate, record_audit

router = APIRouter(prefix="/api/models", tags=["models"])


def _chat_endpoint(model: ModelConfig) -> str:
    base = model.base_url.rstrip("/")
    if not base:
        base = "https://api.openai.com/v1" if model.provider == "OpenAI" else "https://ark.cn-beijing.volces.com/api/v3"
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


def _assert_capability_valid(capabilities: list[str], model_name: str, embedding_model: str) -> None:
    flags = capability_flags(capabilities)
    if not flags:
        raise APIError("VALIDATION_ERROR", "请至少选择一种模型用途：LLM 或 Embedding", 422)
    if flags & CAPABILITY_LLM and not model_name.strip():
        raise APIError("VALIDATION_ERROR", "配置 LLM 用途时必须填写 LLM 模型 ID", 422)
    if flags & CAPABILITY_EMBEDDING and not embedding_model.strip():
        raise APIError("VALIDATION_ERROR", "配置 Embedding 用途时必须填写 Embedding 模型", 422)


def _assert_name_unique(db: Session, name: str, normalized: str, model_id: int | None = None) -> None:
    query = select(ModelConfig.id).where((ModelConfig.name == name) | (ModelConfig.name == normalized))
    if model_id is not None:
        query = query.where(ModelConfig.id != model_id)
    if db.scalar(query.limit(1)):
        raise APIError("VALIDATION_ERROR", f"已存在同名模型配置：{name}", 422)


def _recompute_status(model: ModelConfig) -> None:
    flags = model.capabilities or CAPABILITY_LLM
    if flags == CAPABILITY_EMBEDDING:
        model.status = model.embedding_status or "untested"
    elif flags == CAPABILITY_LLM:
        model.status = model.llm_status or "untested"
    else:
        llm_ok = model.llm_status == "active"
        embedding_ok = model.embedding_status == "active"
        model.status = "active" if llm_ok and embedding_ok else "partial" if llm_ok or embedding_ok else "untested"


@router.get("", response_model=Page[ModelConfigResponse])
def list_models(
    provider: str | None = None,
    capability: str | None = None,
    keyword: str | None = None,
    page: int = 1,
    page_size: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    query = db.query(ModelConfig)
    if provider:
        query = query.where(ModelConfig.provider == provider)
    if keyword:
        query = query.where(or_(ModelConfig.name.ilike(f"%{keyword}%"), ModelConfig.model_name.ilike(f"%{keyword}%")))
    if capability == "llm":
        query = query.where((ModelConfig.capabilities & CAPABILITY_LLM) != 0)
    elif capability == "embedding":
        query = query.where((ModelConfig.capabilities & CAPABILITY_EMBEDDING) != 0)
    result = paginate(query, page, page_size)
    return page_response(result, lambda item: serialize_model(item, settings.encryption_key))


@router.post("", response_model=ModelConfigResponse, status_code=201)
def create_model(
    payload: ModelConfigCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
    settings: Settings = Depends(get_settings),
):
    capabilities = list(dict.fromkeys(payload.capabilities))
    _assert_capability_valid(capabilities, payload.model_name, payload.embedding_model)
    name = payload.name.strip()
    _assert_name_unique(db, name, payload.name, None)
    model = ModelConfig(
        provider=payload.provider,
        name=name,
        model_name=payload.model_name.strip(),
        api_key_encrypted=encrypt_secret(payload.api_key, settings.encryption_key),
        base_url=payload.base_url,
        embedding_model=payload.embedding_model.strip(),
        status="untested",
        llm_status="untested",
        embedding_status="untested",
    )
    db.add(model)
    db.flush()
    model.capabilities = capability_flags(capabilities)
    db.commit()
    record_audit(db, user.username, "create", "model", model.id, {"provider": model.provider, "name": model.name, "capabilities": capabilities})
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
    capabilities = values.pop("capabilities", None)
    requested_model_name = values.get("model_name", model.model_name)
    requested_embedding_name = values.get("embedding_model", model.embedding_model)
    if capabilities is not None:
        _assert_capability_valid(list(dict.fromkeys(capabilities)), requested_model_name, requested_embedding_name)
    elif model.capabilities:
        _assert_capability_valid(capabilities_list(model.capabilities), requested_model_name, requested_embedding_name)
    if "name" in values and values["name"] != model.name:
        _assert_name_unique(db, values["name"], values["name"], model.id)
    for field, value in values.items():
        setattr(model, field, value)
    if capabilities is not None:
        model.capabilities = capability_flags(capabilities)
    if api_key:
        model.llm_status = "untested"
        model.embedding_status = "untested"
    _recompute_status(model)
    record_audit(db, user.username, "update", "model", model.id, {"fields": list(values), "capabilities": capabilities_list(model.capabilities)})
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
    if not (model.capabilities or CAPABILITY_LLM) & CAPABILITY_LLM:
        raise APIError("VALIDATION_ERROR", "该配置仅提供 Embedding 能力，不支持 LLM 连接测试", 422)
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
    model.llm_status = "active"
    _recompute_status(model)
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
    if not (model.capabilities or CAPABILITY_LLM) & CAPABILITY_EMBEDDING:
        raise APIError("VALIDATION_ERROR", "该配置不支持 Embedding 能力", 422)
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
        model.embedding_status = "active"
        _recompute_status(model)
        db.commit()
        return ModelTestResponse(success=True, latency_ms=latency)
    except httpx.HTTPStatusError as exc:
        detail = f"HTTP {exc.response.status_code} {exc.response.reason_phrase}"
        raise APIError("CONNECTION_FAILED", "Embedding 测试失败", 502, detail) from exc
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "Embedding 测试失败", 502, str(exc)) from exc
