from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.crypto import decrypt_secret, encrypt_secret, mask_secret
from app.database import get_db
from app.deps import get_current_user
from app.errors import NOT_FOUND, PARAM_ERROR, STATE_CONFLICT, ApiError, ok
from app.models import Agent, AgentModelBinding, ModelProvider
from app.schemas import ModelBindingIn, ProviderIn, ProviderUpdateIn
from app.serializers import model_binding_out, provider_out
from app.services import audit, llm

router = APIRouter(tags=["model-providers"])



def _masked(p: ModelProvider) -> str:
    try:
        return mask_secret(decrypt_secret(p.api_key_encrypted))
    except Exception:  # noqa: BLE001
        return "****"


@router.get("/model-providers")
def list_providers(db: Session = Depends(get_db), user=Depends(get_current_user)):
    rows = db.execute(select(ModelProvider).order_by(ModelProvider.created_at)).scalars().all()
    return ok({"items": [provider_out(p, _masked(p)) for p in rows],
               "default_embedding_model": settings.DEFAULT_EMBEDDING_MODEL})


@router.post("/model-providers")
def create_provider(body: ProviderIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = ModelProvider(name=body.name, provider_type=body.provider_type,
                      api_key_encrypted=encrypt_secret(body.api_key), base_url=body.base_url,
                      available_models=body.available_models, embedding_models=body.embedding_models,
                      status="unverified" if body.api_key else "unconfigured")
    db.add(p)
    db.commit()
    db.refresh(p)
    audit.record(db, operator=user.username, action="provider.create", target_type="provider", target_id=p.id)
    return ok(provider_out(p, _masked(p)), "已创建")


@router.get("/model-providers/{provider_id}")
def get_provider(provider_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = db.get(ModelProvider, provider_id)
    if not p:
        raise ApiError(NOT_FOUND, "供应商不存在")
    return ok(provider_out(p, _masked(p)))


@router.put("/model-providers/{provider_id}")
def update_provider(provider_id: str, body: ProviderUpdateIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = db.get(ModelProvider, provider_id)
    if not p:
        raise ApiError(NOT_FOUND, "供应商不存在")
    for f in ("name", "provider_type", "base_url"):
        v = getattr(body, f)
        if v is not None:
            setattr(p, f, v)
    if body.api_key:
        p.api_key_encrypted = encrypt_secret(body.api_key)
        p.status = "unverified"
    if body.available_models is not None:
        p.available_models = body.available_models
    if body.embedding_models is not None:
        p.embedding_models = body.embedding_models
    db.commit()
    db.refresh(p)
    audit.record(db, operator=user.username, action="provider.update", target_type="provider", target_id=p.id)
    return ok(provider_out(p, _masked(p)), "已更新")


@router.post("/model-providers/{provider_id}/test")
def test_provider(provider_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = db.get(ModelProvider, provider_id)
    if not p:
        raise ApiError(NOT_FOUND, "供应商不存在")
    key = decrypt_secret(p.api_key_encrypted)
    if not key:
        raise ApiError(PARAM_ERROR, "缺少 API Key")
    if not p.available_models:
        raise ApiError(PARAM_ERROR, "请先声明至少一个对话模型")
    model = p.available_models[0]
    try:
        llm.ping_model(base_url=llm.base_url_for(p.provider_type, p.base_url), api_key=key, model=model)
        p.status = "verified"
        p.last_error = ""
        db.commit()
        return ok({"status": "verified", "model": model}, "连接测试成功")
    except Exception as exc:  # noqa: BLE001
        p.status = "error"
        p.last_error = str(exc)[:500]
        db.commit()
        raise ApiError(STATE_CONFLICT, f"连接测试失败：{exc}")


@router.post("/model-providers/{provider_id}/test-embedding")
def test_embedding(provider_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = db.get(ModelProvider, provider_id)
    if not p:
        raise ApiError(NOT_FOUND, "供应商不存在")
    if not p.embedding_models:
        raise ApiError(PARAM_ERROR, "请先声明 Embedding 模型")
    model = p.embedding_models[0]
    try:
        llm.embed_texts(base_url=llm.base_url_for(p.provider_type, p.base_url),
                        api_key=decrypt_secret(p.api_key_encrypted), model=model, texts=["ping"])
        return ok({"success": True, "model": model}, "Embedding 测试成功")
    except Exception as exc:  # noqa: BLE001
        return ok({"success": False, "model": model, "error": str(exc)[:300]}, "Embedding 测试失败")


@router.get("/model-providers/{provider_id}/models")
def provider_models(provider_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    p = db.get(ModelProvider, provider_id)
    if not p:
        raise ApiError(NOT_FOUND, "供应商不存在")
    return ok({"available_models": p.available_models or [], "embedding_models": p.embedding_models or [],
               "default_base_url": llm.base_url_for(p.provider_type, "")})


@router.put("/agents/{agent_id}/model")
def bind_model(agent_id: str, body: ModelBindingIn, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    provider = db.get(ModelProvider, body.provider_id)
    if not provider:
        raise ApiError(NOT_FOUND, "模型供应商不存在")
    binding = agent.model_binding
    if binding:
        binding.provider_id = body.provider_id
        binding.model_name = body.model_name
        binding.temperature = body.temperature
        binding.max_tokens = body.max_tokens
        binding.top_p = body.top_p
    else:
        db.add(AgentModelBinding(agent_id=agent_id, provider_id=body.provider_id, model_name=body.model_name,
                                 temperature=body.temperature, max_tokens=body.max_tokens, top_p=body.top_p))
    db.commit()
    db.refresh(agent)
    audit.record(db, operator=user.username, action="model.bind", target_type="agent", target_id=agent_id,
                 detail={"model_name": body.model_name})
    return ok(model_binding_out(agent.model_binding), "已绑定")


@router.get("/agents/{agent_id}/model")
def get_binding(agent_id: str, db: Session = Depends(get_db), user=Depends(get_current_user)):
    agent = db.get(Agent, agent_id)
    if not agent or agent.status == "deleted":
        raise ApiError(NOT_FOUND, "Agent 不存在")
    return ok(model_binding_out(agent.model_binding))
