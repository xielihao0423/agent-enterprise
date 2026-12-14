from datetime import datetime, timezone
import uuid

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, JSON, String, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_session_public_id() -> str:
    return f"sess_{uuid.uuid4().hex[:20]}"


def new_agent_public_id() -> str:
    return f"ag_{uuid.uuid4().hex[:20]}"


def new_trace_public_id() -> str:
    return f"trace_{uuid.uuid4().hex[:20]}"


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(100), default="")
    role: Mapped[str] = mapped_column(String(20), default="user")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Agent(TimestampMixin, Base):
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=new_agent_public_id)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)

    @property
    def agent_key(self) -> str:
        return self.public_id or f"agent_{self.id:020d}"

    role_files: Mapped[list["RoleFile"]] = relationship(back_populates="agent", cascade="all, delete-orphan")
    model_binding: Mapped["AgentModelBinding | None"] = relationship(back_populates="agent", cascade="all, delete-orphan", uselist=False)
    skill_bindings: Mapped[list["AgentSkillBinding"]] = relationship(back_populates="agent", cascade="all, delete-orphan")
    kb_bindings: Mapped[list["AgentKnowledgeBinding"]] = relationship(back_populates="agent", cascade="all, delete-orphan")
    sessions: Mapped[list["Session"]] = relationship(back_populates="agent", cascade="all, delete-orphan")


class RoleFile(TimestampMixin, Base):
    __tablename__ = "agent_role_files"
    __table_args__ = (UniqueConstraint("agent_id", "file_type", name="uq_agent_role_file"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    file_type: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text, default="")
    version_count: Mapped[int] = mapped_column(Integer, default=0)

    agent: Mapped[Agent] = relationship(back_populates="role_files")
    versions: Mapped[list["RoleFileVersion"]] = relationship(back_populates="role_file", cascade="all, delete-orphan")


class RoleFileVersion(TimestampMixin, Base):
    __tablename__ = "agent_role_file_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    role_file_id: Mapped[int] = mapped_column(ForeignKey("agent_role_files.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(100))
    note: Mapped[str] = mapped_column(String(255), default="")

    role_file: Mapped[RoleFile] = relationship(back_populates="versions")


class ModelConfig(TimestampMixin, Base):
    __tablename__ = "models"

    id: Mapped[int] = mapped_column(primary_key=True)
    provider: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(200))
    model_name: Mapped[str] = mapped_column(String(200))
    api_key_encrypted: Mapped[str] = mapped_column(Text)
    base_url: Mapped[str] = mapped_column(String(500), default="")
    embedding_model: Mapped[str] = mapped_column(String(200), default="")
    # Bit flags keep old rows compatible: bit 1 = LLM, bit 2 = Embedding.
    capabilities: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(20), default="untested")
    embedding_status: Mapped[str] = mapped_column(String(20), default="untested")
    llm_status: Mapped[str] = mapped_column(String(20), default="untested")


class AgentModelBinding(TimestampMixin, Base):
    __tablename__ = "agent_model_bindings"
    __table_args__ = (UniqueConstraint("agent_id", name="uq_agent_model_binding"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    model_id: Mapped[int] = mapped_column(ForeignKey("models.id", ondelete="CASCADE"))
    temperature: Mapped[float] = mapped_column(Float, default=0.7)
    max_tokens: Mapped[int] = mapped_column(Integer, default=2048)
    top_p: Mapped[float] = mapped_column(Float, default=0.9)

    agent: Mapped[Agent] = relationship(back_populates="model_binding")
    model: Mapped[ModelConfig] = relationship()


class Skill(TimestampMixin, Base):
    __tablename__ = "skills"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    version: Mapped[str] = mapped_column(String(50), default="1.0.0")
    latest_version: Mapped[str] = mapped_column(String(50), default="1.0.0")
    source_type: Mapped[str] = mapped_column(String(20), default="platform", index=True)
    status: Mapped[str] = mapped_column(String(20), default="enabled", index=True)
    is_preset: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)
    install_url: Mapped[str] = mapped_column(String(1000), default="")
    file_path: Mapped[str] = mapped_column(String(1000), default="")
    content: Mapped[str] = mapped_column(Text, default="")


class AgentSkillBinding(TimestampMixin, Base):
    __tablename__ = "agent_skill_bindings"
    __table_args__ = (UniqueConstraint("agent_id", "skill_id", name="uq_agent_skill_binding"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20), default="enabled")

    agent: Mapped[Agent] = relationship(back_populates="skill_bindings")
    skill: Mapped[Skill] = relationship()


class KnowledgeBase(TimestampMixin, Base):
    __tablename__ = "knowledge_bases"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    description: Mapped[str] = mapped_column(Text, default="")
    embedding_mode: Mapped[str] = mapped_column(String(20), default="local_hash", index=True)
    embedding_model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id", ondelete="SET NULL"), nullable=True)
    chunk_size: Mapped[int] = mapped_column(Integer, default=800)
    overlap: Mapped[int] = mapped_column(Integer, default=100)


class KnowledgeDocument(TimestampMixin, Base):
    __tablename__ = "knowledge_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    knowledge_base_id: Mapped[int] = mapped_column(ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(500))
    file_type: Mapped[str] = mapped_column(String(20))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True)
    error: Mapped[str] = mapped_column(Text, default="")
    content: Mapped[str] = mapped_column(Text, default="")
    chunk_count: Mapped[int] = mapped_column(Integer, default=0)

    chunks: Mapped[list["KnowledgeChunk"]] = relationship(back_populates="document", cascade="all, delete-orphan")


class KnowledgeChunk(TimestampMixin, Base):
    __tablename__ = "knowledge_chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    knowledge_base_id: Mapped[int] = mapped_column(ForeignKey("knowledge_bases.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("knowledge_documents.id", ondelete="CASCADE"), index=True)
    chunk_index: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    vector: Mapped[list[float]] = mapped_column(JSON, default=list)

    document: Mapped[KnowledgeDocument] = relationship(back_populates="chunks")


class AgentKnowledgeBinding(TimestampMixin, Base):
    __tablename__ = "agent_kb_bindings"
    __table_args__ = (UniqueConstraint("agent_id", "knowledge_base_id", name="uq_agent_kb_binding"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    knowledge_base_id: Mapped[int] = mapped_column(ForeignKey("knowledge_bases.id", ondelete="CASCADE"))
    top_k: Mapped[int] = mapped_column(Integer, default=5)
    score_threshold: Mapped[float] = mapped_column(Float, default=0.1)
    status: Mapped[str] = mapped_column(String(20), default="enabled")

    agent: Mapped[Agent] = relationship(back_populates="kb_bindings")
    knowledge_base: Mapped[KnowledgeBase] = relationship()


class LongTermMemory(TimestampMixin, Base):
    __tablename__ = "long_term_memories"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    scope: Mapped[str] = mapped_column(String(20), default="agent", index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), nullable=True, index=True)
    content: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20), default="manual")
    relevance_score: Mapped[float] = mapped_column(Float, default=1.0)


class FeishuBot(TimestampMixin, Base):
    __tablename__ = "feishu_bots"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), index=True)
    # Scan binding fields. `app_id` remains nullable until QR binding completes.
    app_id: Mapped[str | None] = mapped_column(String(200), unique=True, nullable=True)
    app_secret_encrypted: Mapped[str] = mapped_column(Text, default="")
    binding_code: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    binding_payload: Mapped[str] = mapped_column(Text, default="")
    binding_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_token_encrypted: Mapped[str] = mapped_column(Text, default="")
    encrypt_key_encrypted: Mapped[str] = mapped_column(Text, default="")
    user_access_token_encrypted: Mapped[str] = mapped_column(Text, default="")
    user_refresh_token_encrypted: Mapped[str] = mapped_column(Text, default="")
    user_access_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_refresh_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_token_scope: Mapped[str] = mapped_column(Text, default="")
    user_authorization_status: Mapped[str] = mapped_column(String(20), default="not_authorized")
    user_authorization_detail: Mapped[str] = mapped_column(String(500), default="")
    mode: Mapped[str] = mapped_column(String(20), default="webhook")
    agent_id: Mapped[int | None] = mapped_column(ForeignKey("agents.id", ondelete="SET NULL"), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="offline")


class Session(TimestampMixin, Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=new_session_public_id)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    title: Mapped[str] = mapped_column(String(255), default="新会话")
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    source: Mapped[str] = mapped_column(String(20), default="web")
    external_id: Mapped[str | None] = mapped_column(String(255), index=True, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    agent: Mapped[Agent] = relationship(back_populates="sessions")
    messages: Mapped[list["Message"]] = relationship(back_populates="session", cascade="all, delete-orphan")


class Message(TimestampMixin, Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(20), index=True)
    content: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="final", index=True)
    message_id: Mapped[str] = mapped_column(String(64), unique=True)
    parent_message_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # Feishu om_ id on the user message; unique-dedups at-least-once redelivered events.
    feishu_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True, unique=True)
    attachments: Mapped[list[dict]] = mapped_column(JSON, default=list)
    token_usage: Mapped[dict] = mapped_column(JSON, default=dict)

    session: Mapped[Session] = relationship(back_populates="messages")


class ExecutionTrace(TimestampMixin, Base):
    __tablename__ = "execution_traces"

    id: Mapped[int] = mapped_column(primary_key=True)
    public_id: Mapped[str] = mapped_column(String(64), unique=True, index=True, default=new_trace_public_id)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[str] = mapped_column(String(64), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running", index=True)
    error: Mapped[str] = mapped_column(Text, default="")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    events: Mapped[list[dict]] = mapped_column(JSON, default=list)

    tool_calls: Mapped[list["ToolCall"]] = relationship(back_populates="trace", cascade="all, delete-orphan", order_by="ToolCall.id")

    @property
    def trace_key(self) -> str:
        return self.public_id or f"trace_{self.id:020d}"


class ToolCall(TimestampMixin, Base):
    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    trace_id: Mapped[int] = mapped_column(ForeignKey("execution_traces.id", ondelete="CASCADE"), index=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    tool_name: Mapped[str] = mapped_column(String(200), index=True)
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="success")
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)

    trace: Mapped[ExecutionTrace] = relationship(back_populates="tool_calls")


class AuditLog(TimestampMixin, Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(100), index=True)
    action: Mapped[str] = mapped_column(String(100), index=True)
    object_type: Mapped[str] = mapped_column(String(100), index=True)
    object_id: Mapped[str] = mapped_column(String(100), index=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)


class TokenUsage(TimestampMixin, Base):
    __tablename__ = "token_usages"

    id: Mapped[int] = mapped_column(primary_key=True)
    agent_id: Mapped[int] = mapped_column(ForeignKey("agents.id", ondelete="CASCADE"), index=True)
    model_id: Mapped[int | None] = mapped_column(ForeignKey("models.id", ondelete="SET NULL"), nullable=True)
    session_id: Mapped[int | None] = mapped_column(ForeignKey("sessions.id", ondelete="SET NULL"), nullable=True)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0)


class RequestLog(TimestampMixin, Base):
    __tablename__ = "request_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    method: Mapped[str] = mapped_column(String(10), index=True)
    path: Mapped[str] = mapped_column(String(500), index=True)
    status_code: Mapped[int] = mapped_column(Integer, index=True)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    request_summary: Mapped[str] = mapped_column(Text, default="")
    error_code: Mapped[str] = mapped_column(String(100), default="")
