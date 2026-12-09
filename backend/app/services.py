import csv
import io
import json
import re
import time
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.errors import APIError
from app.models import (
    Agent,
    AgentKnowledgeBinding,
    AgentModelBinding,
    AgentSkillBinding,
    KnowledgeBase,
    KnowledgeChunk,
    LongTermMemory,
    ModelConfig,
    RoleFile,
)
from app.security import decrypt_secret
from app.utils import cosine_similarity, keyword_score, local_hash_vector

ROLE_FILE_TYPES = ("Agent.md", "USER.md", "IDENTITY.md", "SOUL.md")
SUPPORTED_DOCUMENT_TYPES = {".pdf", ".docx", ".txt", ".md", ".csv"}


def seed_initial_users(db: Session, settings: Settings) -> None:
    from app.models import User
    from app.security import hash_password

    if not db.scalar(select(User.id).limit(1)):
        db.add_all(
            [
                User(username="admin", password_hash=hash_password(settings.bootstrap_admin_password), display_name="管理员", role="admin"),
                User(username="user", password_hash=hash_password(settings.bootstrap_user_password), display_name="普通用户", role="user"),
            ]
        )
        db.commit()


LEGACY_PRESET_SKILL_NAMES = ("知识库检索", "文档解析", "飞书消息")


def cleanup_legacy_preset_skills(db: Session) -> None:
    """Remove the three former built-in Skills from fresh and existing databases."""
    from app.models import AgentSkillBinding, Skill

    skills = db.scalars(
        select(Skill).where(Skill.is_preset.is_(True), Skill.name.in_(LEGACY_PRESET_SKILL_NAMES))
    ).all()
    for skill in skills:
        db.query(AgentSkillBinding).where(AgentSkillBinding.skill_id == skill.id).delete(synchronize_session=False)
        db.delete(skill)
    db.commit()


CAPABILITY_LLM = 1
CAPABILITY_EMBEDDING = 2


def capability_flags(capabilities: list[str]) -> int:
    flags = 0
    if "llm" in capabilities:
        flags |= CAPABILITY_LLM
    if "embedding" in capabilities:
        flags |= CAPABILITY_EMBEDDING
    return flags


def capabilities_list(flags: int | None) -> list[str]:
    # Missing/zero on old rows is treated as an LLM model for compatibility.
    flags = flags or CAPABILITY_LLM
    result: list[str] = []
    if flags & CAPABILITY_LLM:
        result.append("llm")
    if flags & CAPABILITY_EMBEDDING:
        result.append("embedding")
    return result


def serialize_model(model: ModelConfig, encryption_key: str) -> dict[str, Any]:
    from app.security import decrypt_secret, mask_secret

    try:
        secret = decrypt_secret(model.api_key_encrypted, encryption_key)
    except ValueError:
        secret = "invalid"
    data = {
        "id": model.id,
        "provider": model.provider,
        "name": model.name,
        "model_name": model.model_name,
        "api_key_masked": mask_secret(secret),
        "base_url": model.base_url,
        "embedding_model": model.embedding_model,
        "capabilities": capabilities_list(model.capabilities),
        "status": model.status,
        "llm_status": model.llm_status or "untested",
        "embedding_status": model.embedding_status or "untested",
        "created_at": model.created_at.isoformat(),
        "updated_at": model.updated_at.isoformat(),
    }
    return data


def parse_document(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix not in SUPPORTED_DOCUMENT_TYPES:
        raise APIError("VALIDATION_ERROR", f"不支持的文档类型：{suffix}", 422)
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text() or "" for page in reader.pages).strip()
    if suffix == ".docx":
        from docx import Document

        document = Document(io.BytesIO(data))
        return "\n".join(paragraph.text for paragraph in document.paragraphs if paragraph.text).strip()
    if suffix == ".csv":
        text = data.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(text)))
        return "\n".join(" | ".join(row) for row in rows if row).strip()
    return data.decode("utf-8-sig").strip()


def chunk_text(text: str, chunk_size: int = 800, overlap: int = 100) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    if chunk_size <= overlap:
        raise APIError("VALIDATION_ERROR", "chunk_size 必须大于 overlap", 422)
    chunks: list[str] = []
    start = 0
    while start < len(text):
        chunks.append(text[start : start + chunk_size])
        if start + chunk_size >= len(text):
            break
        start += chunk_size - overlap
    return chunks


def _embedding_endpoint(model: ModelConfig) -> str:
    base = model.base_url.rstrip("/")
    if not base:
        base = "https://api.openai.com/v1" if model.provider == "OpenAI" else "https://ark.cn.volces.com/api/v3"
    if base.endswith("/embeddings"):
        return base
    return f"{base}/embeddings"


def embed_texts(db: Session, knowledge_base: KnowledgeBase, texts: list[str], settings: Settings) -> list[list[float]]:
    if not texts:
        return []
    if knowledge_base.embedding_mode != "api":
        return [local_hash_vector(text) for text in texts]
    if knowledge_base.embedding_model_id is None:
        raise APIError("CONNECTION_FAILED", "API 向量模式需要绑定 Embedding 模型", 502)
    model = db.get(ModelConfig, knowledge_base.embedding_model_id)
    if model is None:
        raise APIError("NOT_FOUND", "Embedding 模型不存在", 404)
    api_key = decrypt_secret(model.api_key_encrypted, settings.encryption_key)
    payload = {
        "model": model.embedding_model,
        "input": texts,
    }
    try:
        response = httpx.post(
            _embedding_endpoint(model),
            headers={"Authorization": f"Bearer {api_key}"},
            json=payload,
            timeout=settings.request_timeout_seconds,
        )
        response.raise_for_status()
        payload_json = response.json()
        return [list(map(float, item["embedding"])) for item in payload_json["data"]]
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "Embedding 接口调用失败", 502, str(exc)) from exc


def search_knowledge(
    db: Session,
    knowledge_base: KnowledgeBase,
    query: str,
    top_k: int = 5,
    score_threshold: float = 0.1,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    settings = settings or get_settings()
    query_vector = embed_texts(db, knowledge_base, [query], settings)[0]
    chunks = db.scalars(select(KnowledgeChunk).where(KnowledgeChunk.knowledge_base_id == knowledge_base.id)).all()
    scored: list[dict[str, Any]] = []
    for chunk in chunks:
        vector_score = cosine_similarity(query_vector, chunk.vector or [])
        keyword = keyword_score(query, chunk.content)
        score = 0.7 * vector_score + 0.3 * keyword
        if score >= score_threshold:
            scored.append(
                {
                    "chunk_id": chunk.id,
                    "document_id": chunk.document_id,
                    "filename": chunk.document.filename,
                    "content": chunk.content,
                    "vector_score": round(vector_score, 6),
                    "keyword_score": round(keyword, 6),
                    "score": round(score, 6),
                }
            )
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


def search_agent_knowledge(
    db: Session,
    agent_id: int,
    query: str,
    top_k: int = 5,
    knowledge_base_id: int = 0,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Search only enabled KB bindings owned by the requesting Agent."""
    if not query.strip():
        raise APIError("VALIDATION_ERROR", "知识库检索 query 不能为空", 422)
    if type(top_k) is not int or not 1 <= top_k <= 20:
        raise APIError("VALIDATION_ERROR", "知识库检索 top_k 必须为 1-20", 422)
    bindings = db.scalars(
        select(AgentKnowledgeBinding).where(
            AgentKnowledgeBinding.agent_id == agent_id,
            AgentKnowledgeBinding.status == "enabled",
        )
    ).all()
    if knowledge_base_id:
        bindings = [item for item in bindings if item.knowledge_base_id == knowledge_base_id]
    if not bindings:
        raise APIError("VALIDATION_ERROR", "当前 Agent 未绑定匹配的已启用知识库", 422)
    results: list[dict[str, Any]] = []
    for binding in bindings:
        for item in search_knowledge(
            db,
            binding.knowledge_base,
            query.strip(),
            min(top_k, binding.top_k),
            binding.score_threshold,
            settings,
        ):
            results.append({
                **item,
                "knowledge_base_id": binding.knowledge_base_id,
                "knowledge_base_name": binding.knowledge_base.name,
            })
    results.sort(key=lambda item: item["score"], reverse=True)
    return results[:top_k]


def build_instruction(db: Session, agent: Agent) -> str:
    role_files = db.scalars(select(RoleFile).where(RoleFile.agent_id == agent.id)).all()
    by_type = {role_file.file_type: role_file.content for role_file in role_files}
    sections = [by_type.get(role_type, "") for role_type in ROLE_FILE_TYPES]
    instruction = "\n\n".join(section for section in sections if section)
    if not instruction:
        instruction = "你是 agent-ent 管理的助手。缺少信息时明确说明不确定。"

    bindings = db.scalars(
        select(AgentSkillBinding).where(AgentSkillBinding.agent_id == agent.id, AgentSkillBinding.status == "enabled")
    ).all()
    if bindings:
        descriptions: list[str] = []
        for binding in bindings:
            skill = binding.skill
            if skill.source_type in {"external", "uploaded"}:
                # External and uploaded Skill bodies/descriptions never enter the system prompt.
                descriptions.append(f"- {skill.name} (version {skill.version}; approved)")
            else:
                descriptions.append(f"- {skill.name}: {skill.description}")
        instruction += "\n\n## 可用 Skill（仅元数据，外部正文不进入提示词）\n" + "\n".join(descriptions)
    return instruction


def build_runtime_context(db: Session, session, query: str, settings: Settings | None = None, preload_knowledge: bool = False) -> dict[str, Any]:
    settings = settings or get_settings()
    agent = session.agent
    instruction = build_instruction(db, agent)

    knowledge_results: list[dict[str, Any]] = []
    if preload_knowledge:
        kb_bindings = db.scalars(
            select(AgentKnowledgeBinding).where(AgentKnowledgeBinding.agent_id == agent.id, AgentKnowledgeBinding.status == "enabled")
        ).all()
        for binding in kb_bindings:
            knowledge_results.extend(
                search_knowledge(db, binding.knowledge_base, query, binding.top_k, binding.score_threshold, settings)
            )

    memories = db.scalars(select(LongTermMemory).where(LongTermMemory.agent_id == agent.id)).all()
    relevant_memories = sorted(memories, key=lambda item: keyword_score(query, item.content), reverse=True)[:10]

    model_binding = db.scalars(select(AgentModelBinding).where(AgentModelBinding.agent_id == agent.id)).first()
    model_config = model_binding.model if model_binding else None
    runtime_model: dict[str, Any] = {}
    if model_binding and model_config:
        runtime_model = {
            "provider": model_config.provider,
            "model_name": model_config.model_name,
            "api_key": decrypt_secret(model_config.api_key_encrypted, settings.encryption_key),
            "base_url": model_config.base_url,
            "temperature": model_binding.temperature,
            "max_tokens": model_binding.max_tokens,
            "top_p": model_binding.top_p,
        }

    prompt_parts = [instruction]
    if relevant_memories:
        prompt_parts.append("## 相关长期记忆\n" + "\n".join(f"- {item.content}" for item in relevant_memories))
    if knowledge_results:
        prompt_parts.append(
            "## 知识库检索结果\n"
            + "\n".join(f"- {item['content']} (source: {item['filename']})" for item in knowledge_results)
        )
    prompt_parts.append("## 用户问题\n" + query)
    return {
        "instruction": instruction,
        "knowledge_results": knowledge_results,
        "memories": relevant_memories,
        "model": runtime_model,
        "prompt": "\n\n".join(prompt_parts),
    }


def send_feishu_text(bot, content: str, receive_id: str, receive_id_type: str = "chat_id", settings: Settings | None = None) -> dict[str, Any]:
    settings = settings or get_settings()
    app_secret = decrypt_secret(bot.app_secret_encrypted, settings.encryption_key)
    started = time.perf_counter()
    try:
        token_response = httpx.post(
            "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal",
            json={"app_id": bot.app_id, "app_secret": app_secret},
            timeout=settings.request_timeout_seconds,
        )
        token_response.raise_for_status()
        token = token_response.json()["tenant_access_token"]
        message_response = httpx.post(
            "https://open.feishu.cn/open-apis/im/v1/messages",
            params={"receive_id_type": receive_id_type},
            headers={"Authorization": f"Bearer {token}"},
            json={"receive_id": receive_id, "msg_type": "text", "content": json.dumps({"text": content}, ensure_ascii=False)},
            timeout=settings.request_timeout_seconds,
        )
        message_response.raise_for_status()
        return {"success": True, "latency_ms": int((time.perf_counter() - started) * 1000), "response": message_response.json()}
    except Exception as exc:
        raise APIError("CONNECTION_FAILED", "飞书消息发送失败", 502, str(exc)) from exc
