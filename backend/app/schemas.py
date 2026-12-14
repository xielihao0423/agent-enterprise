from datetime import datetime
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")


class ErrorBody(BaseModel):
    code: str
    message: str
    detail: str | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody


class LoginRequest(BaseModel):
    username: str
    password: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserResponse"


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    role: str
    is_active: bool


class Page(BaseModel, Generic[T]):
    items: list[T]
    page: int
    page_size: int
    total: int
    pages: int


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""


class AgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    status: Literal["active", "inactive", "deleted"] | None = None


class AgentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_key: str = ""
    name: str
    description: str
    status: str
    created_at: datetime
    updated_at: datetime


class RoleFileUpdate(BaseModel):
    content: str


class RoleFileResponse(BaseModel):
    file_type: str
    content: str
    version_count: int
    updated_at: datetime


class RoleFileVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version_number: int
    content: str
    author: str
    note: str
    created_at: datetime


class ModelConfigCreate(BaseModel):
    provider: Literal["ARK", "OpenAI"]
    name: str = Field(min_length=1, max_length=200)
    model_name: str = Field(default="", max_length=200)
    api_key: str = Field(min_length=8)
    base_url: str = ""
    embedding_model: str = Field(default="", max_length=200)
    capabilities: list[Literal["llm", "embedding"]] = Field(default_factory=lambda: ["llm"])


class ModelConfigUpdate(BaseModel):
    provider: Literal["ARK", "OpenAI"] | None = None
    name: str | None = None
    model_name: str | None = None
    api_key: str | None = Field(default=None, min_length=8)
    base_url: str | None = None
    embedding_model: str | None = None
    capabilities: list[Literal["llm", "embedding"]] | None = None


class ModelConfigResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    provider: str
    name: str
    model_name: str
    api_key_masked: str
    base_url: str
    embedding_model: str
    capabilities: list[str]
    status: str
    llm_status: str
    embedding_status: str
    created_at: datetime
    updated_at: datetime


class ModelTestResponse(BaseModel):
    success: bool
    latency_ms: int
    error: str = ""


class AgentModelBindingRequest(BaseModel):
    model_id: int = Field(gt=0)
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=2048, ge=1, le=200_000)
    top_p: float = Field(default=0.9, ge=0, le=1)


class AgentModelBindingResponse(BaseModel):
    agent_id: int
    model_id: int
    temperature: float
    max_tokens: int
    top_p: float


class SkillCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    version: str = "1.0.0"
    latest_version: str = "1.0.0"
    source_type: Literal["platform", "preset", "local", "external", "uploaded"] = "platform"
    status: Literal["enabled", "disabled", "pending"] = "enabled"
    is_preset: bool = False
    requires_approval: bool = False
    install_url: str = ""
    file_path: str = ""
    content: str = ""


class SkillUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    version: str | None = None
    latest_version: str | None = None
    status: Literal["enabled", "disabled", "pending"] | None = None
    content: str | None = None


class SkillResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    version: str
    latest_version: str
    source_type: str
    status: str
    is_preset: bool
    requires_approval: bool
    install_url: str
    file_path: str
    source_dir: str
    relative_dir: str
    upgrade_available: bool
    created_at: datetime
    updated_at: datetime


class SkillDirectoryResponse(BaseModel):
    path: str
    exists: bool
    discovered: int
    accepted: int


class SkillScanResponse(BaseModel):
    directories: list[SkillDirectoryResponse]
    total: int
    existing_directories: int
    skills: list[SkillResponse]


class SkillFileResponse(BaseModel):
    path: str
    size: int


class SkillDetailResponse(SkillResponse):
    skill_md: str
    metadata: dict[str, Any]
    size: int
    files: list[SkillFileResponse]


class SkillInstallURLRequest(BaseModel):
    url: str
    name: str = ""


class SkillHubSearchRequest(BaseModel):
    query: str


class SkillHubInstallRequest(BaseModel):
    skill_id: str


class AgentSkillBindingsRequest(BaseModel):
    skill_ids: list[int]


class AgentSkillBindingResponse(BaseModel):
    skill_id: int
    status: str
    name: str


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = ""
    embedding_mode: Literal["local_hash", "api"] = "local_hash"
    embedding_model_id: int | None = None
    chunk_size: int = Field(default=800, ge=100, le=4000)
    overlap: int = Field(default=100, ge=0, le=500)


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    embedding_mode: Literal["local_hash", "api"] | None = None
    embedding_model_id: int | None = None
    chunk_size: int | None = Field(default=None, ge=100, le=4000)
    overlap: int | None = Field(default=None, ge=0, le=500)


class KnowledgeBaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    embedding_mode: str
    embedding_model_id: int | None
    chunk_size: int
    overlap: int
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    file_type: str
    file_size: int
    status: str
    error: str
    chunk_count: int
    created_at: datetime


class KnowledgeSearchRequest(BaseModel):
    query: str = Field(min_length=1)
    top_k: int = Field(default=5, ge=1, le=50)
    score_threshold: float = Field(default=0.1, ge=0, le=1)


class KnowledgeSearchResult(BaseModel):
    chunk_id: int
    document_id: int
    filename: str
    content: str
    vector_score: float
    keyword_score: float
    score: float


class AgentKnowledgeBindingsRequest(BaseModel):
    bindings: list[dict[str, Any]]


class MemoryCreate(BaseModel):
    scope: Literal["agent", "user", "session"]
    content: str = Field(min_length=1)
    user_id: int | None = None
    session_id: int | None = None
    source: Literal["manual", "auto"] = "manual"


class MemoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: int
    scope: str
    user_id: int | None
    session_id: int | None
    content: str
    source: str
    relevance_score: float
    created_at: datetime


class FeishuBotCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    mode: Literal["webhook", "long_connection"] = "long_connection"
    agent_id: int | None = None


class FeishuBotScanResponse(BaseModel):
    bot_id: int
    binding_code: str
    authorization_url: str
    qr_svg: str
    expires_at: datetime


class FeishuBotUserAuthorizationResponse(BaseModel):
    bot_id: int
    authorization_url: str
    qr_svg: str
    expires_at: datetime


class FeishuBotUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = None
    mode: Literal["webhook", "long_connection"] | None = None
    agent_id: int | None = None
    status: Literal["online", "offline"] | None = None


class FeishuBotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    app_id: str | None
    app_secret_masked: str
    has_user_access_token: bool = False
    user_authorization_status: str = "not_authorized"
    user_access_token_expires_at: datetime | None = None
    user_authorization_detail: str = ""
    binding_code: str | None
    mode: str
    agent_id: int | None
    status: str
    created_at: datetime
    updated_at: datetime


class SessionCreate(BaseModel):
    agent_id: int
    title: str = "新会话"


class SessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: int
    user_id: int | None
    title: str
    status: str
    source: str
    external_id: str | None
    created_at: datetime
    updated_at: datetime
    closed_at: datetime | None = None
    session_key: str = ""
    agent_name: str = ""
    message_count: int = 0
    trace_count: int = 0
    tool_call_count: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    last_message_at: datetime | None = None


class AttachmentPayload(BaseModel):
    filename: str
    content_type: str = "application/octet-stream"
    size: int = 0
    content_b64: str = ""


class MessageSend(BaseModel):
    content: str = Field(min_length=1)
    attachments: list[AttachmentPayload] = []


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    role: str
    content: str
    status: str
    message_id: str
    parent_message_id: str | None
    attachments: list[dict[str, Any]]
    token_usage: dict[str, Any]
    created_at: datetime


class TraceToolCall(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trace_id: int
    agent_id: int
    session_id: int
    tool_name: str
    input: dict[str, Any]
    output: dict[str, Any]
    status: str
    duration_ms: int
    created_at: datetime


class ExecutionTraceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    trace_key: str = ""
    agent_id: int
    agent_name: str = ""
    session_id: int
    session_key: str = ""
    message_id: str
    status: str
    error: str
    duration_ms: int
    events: list[dict[str, Any]]
    tool_calls: list[TraceToolCall]
    created_at: datetime


class ConversationAuditEntry(BaseModel):
    """A complete Agent run with its messages and persisted tool payloads."""

    trace_id: int
    trace_key: str
    agent_id: int
    agent_name: str
    session_id: int
    session_key: str
    session_title: str
    session_source: str
    message_id: str
    status: str
    error: str
    duration_ms: int
    events: list[dict[str, Any]]
    user_message: MessageResponse | None
    assistant_message: MessageResponse | None
    tool_calls: list[TraceToolCall]
    token_usage: dict[str, Any]
    created_at: datetime


class TokenUsageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    agent_id: int
    agent_name: str = ""
    model_id: int | None
    model_name: str = ""
    session_id: int | None
    session_key: str = ""
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    created_at: datetime


LoginResponse.model_rebuild()
