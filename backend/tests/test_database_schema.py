from app.models import Base

REQUIRED_TABLES = {
    "agents",
    "agent_role_files",
    "agent_role_file_versions",
    "models",
    "agent_model_bindings",
    "skills",
    "agent_skill_bindings",
    "knowledge_bases",
    "knowledge_documents",
    "knowledge_chunks",
    "agent_kb_bindings",
    "long_term_memories",
    "feishu_bots",
    "sessions",
    "messages",
    "execution_traces",
    "tool_calls",
    "audit_logs",
    "token_usages",
    "request_logs",
}


def test_schema_contains_all_business_tables():
    assert REQUIRED_TABLES <= set(Base.metadata.tables)


def test_schema_has_users_table():
    assert "users" in Base.metadata.tables


def test_agent_table_columns():
    assert {"id", "name", "description", "status", "created_at", "updated_at"} <= set(Base.metadata.tables["agents"].columns.keys())


def test_role_file_table_has_version_count():
    assert "version_count" in Base.metadata.tables["agent_role_files"].columns


def test_model_table_stores_encrypted_key():
    assert "api_key_encrypted" in Base.metadata.tables["models"].columns


def test_agent_model_binding_is_unique_per_agent():
    constraints = Base.metadata.tables["agent_model_bindings"].constraints
    assert any(constraint.name == "uq_agent_model_binding" for constraint in constraints)


def test_skill_binding_is_unique():
    constraints = Base.metadata.tables["agent_skill_bindings"].constraints
    assert any(constraint.name == "uq_agent_skill_binding" for constraint in constraints)


def test_chunk_table_has_vector_json():
    assert "vector" in Base.metadata.tables["knowledge_chunks"].columns


def test_trace_has_events_json():
    assert "events" in Base.metadata.tables["execution_traces"].columns


def test_tool_call_has_trace_foreign_key():
    table = Base.metadata.tables["tool_calls"]
    assert any(foreign_key.column.table.name == "execution_traces" for foreign_key in table.foreign_keys)
