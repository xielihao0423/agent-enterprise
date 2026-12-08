"""Pydantic request models."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class LoginIn(BaseModel):
    username: str
    password: str


class AgentIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    avatar: str = ""


class AgentUpdateIn(BaseModel):
    name: str | None = None
    description: str | None = None
    avatar: str | None = None


class StatusIn(BaseModel):
    action: str  # activate / deactivate / restore


class RoleFileIn(BaseModel):
    content: str


class ProviderIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    provider_type: str = "ark"
    api_key: str = ""
    base_url: str = ""
    available_models: list[str] = Field(default_factory=list)
    embedding_models: list[str] = Field(default_factory=list)


class ProviderUpdateIn(BaseModel):
    name: str | None = None
    provider_type: str | None = None
    api_key: str | None = None
    base_url: str | None = None
    available_models: list[str] | None = None
    embedding_models: list[str] | None = None


class ModelBindingIn(BaseModel):
    provider_id: str
    model_name: str
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=4096, ge=1, le=32768)
    top_p: float = Field(default=0.9, gt=0, le=1)


class SkillIn(BaseModel):
    name: str
    description: str = ""
    version: str = "1.0.0"
    instructions: str = ""
    source: str = "builtin"


class SkillBindIn(BaseModel):
    skill_id: str | None = None
    skill_path: str | None = None


class KBIn(BaseModel):
    name: str
    description: str = ""
    embedding_provider_id: str | None = None
    embedding_model: str = ""


class KBBindIn(BaseModel):
    kb_id: str
    top_k: int = Field(default=3, ge=1, le=20)
    similarity_threshold: float = Field(default=0.1, ge=0, le=1)


class SearchIn(BaseModel):
    query: str
    kb_ids: list[str] = Field(default_factory=list)
    document_ids: list[str] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=20)
    similarity_threshold: float = Field(default=0.1, ge=0, le=1)


class MemoryConfigIn(BaseModel):
    agent_scope_enabled: bool | None = None
    user_scope_enabled: bool | None = None
    session_scope_enabled: bool | None = None
    write_strategy: str | None = None


class MemoryIn(BaseModel):
    scope: str
    content: str
    user_id: str = ""
    session_id: str = ""


class FeishuBotIn(BaseModel):
    name: str
    app_id: str
    app_secret: str = ""
    connection_mode: str = "long_polling"


class FeishuBotUpdateIn(BaseModel):
    name: str | None = None
    app_secret: str | None = None
    connection_mode: str | None = None


class FeishuBindIn(BaseModel):
    agent_id: str | None = None


class FeishuSendIn(BaseModel):
    chat_id: str
    text: str = ""
    file_path: str = ""


class SessionCreateIn(BaseModel):
    title: str = ""


class MessageIn(BaseModel):
    content: str = ""
    attachments: list[dict[str, Any]] = Field(default_factory=list)


class SessionStatusIn(BaseModel):
    action: str  # close
