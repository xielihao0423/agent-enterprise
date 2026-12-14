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


def test_session_has_persistent_random_public_id():
    table = Base.metadata.tables["sessions"]
    assert "public_id" in table.columns
    assert table.columns.public_id.unique


def test_sqlite_migration_backfills_random_session_ids(tmp_path, monkeypatch):
    from sqlalchemy import create_engine, text
    from app.main import ensure_sqlite_columns

    engine = create_engine(f"sqlite:///{tmp_path / 'legacy.db'}")
    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE sessions (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE models (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE agents (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE feishu_bots (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE messages (id INTEGER PRIMARY KEY)"))
        connection.execute(text("CREATE TABLE execution_traces (id INTEGER PRIMARY KEY)"))
        connection.execute(text("INSERT INTO sessions (id) VALUES (1), (2)"))
        connection.execute(text("INSERT INTO execution_traces (id) VALUES (1), (2)"))
    monkeypatch.setattr("app.main.get_engine", lambda: engine)
    ensure_sqlite_columns()
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT public_id FROM sessions ORDER BY id")).scalars().all()
        trace_rows = connection.execute(text("SELECT public_id FROM execution_traces ORDER BY id")).scalars().all()
        bot_columns = {row[1] for row in connection.execute(text("PRAGMA table_info(feishu_bots)")).all()}
    assert len(rows) == 2
    assert len(set(rows)) == 2
    assert all(value.startswith("sess_") for value in rows)
    assert len(set(trace_rows)) == 2
    assert all(value.startswith("trace_") for value in trace_rows)
    assert {
        "user_access_token_encrypted",
        "user_refresh_token_encrypted",
        "user_access_token_expires_at",
        "user_refresh_token_expires_at",
        "user_token_scope",
        "user_authorization_status",
        "user_authorization_detail",
    } <= bot_columns


def test_trace_has_persistent_random_public_id():
    table = Base.metadata.tables["execution_traces"]
    assert "public_id" in table.columns
    assert table.columns.public_id.unique
