"""Engine, session factory, and lightweight schema init/migration."""
from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings
from app.models import Base

_is_sqlite = settings.DATABASE_URL.startswith("sqlite")
engine = create_engine(
    settings.DATABASE_URL,
    connect_args={"check_same_thread": False} if _is_sqlite else {},
    pool_pre_ping=True,
    echo=False,
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _ensure_column(table: str, column: str, ddl: str) -> None:
    inspector = inspect(engine)
    if table not in inspector.get_table_names():
        return
    cols = {c["name"] for c in inspector.get_columns(table)}
    if column in cols:
        return
    with engine.begin() as conn:
        conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {ddl}"))


def init_db() -> None:
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    settings.workspaces_dir.mkdir(parents=True, exist_ok=True)
    settings.skills_dir.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    # lightweight migrations for older databases
    _ensure_column("model_providers", "embedding_models", "embedding_models JSON DEFAULT '[]'")
    _ensure_column("skill_install_requests", "skill_url", "skill_url VARCHAR(500) DEFAULT ''")
    _ensure_column("knowledge_bases", "embedding_provider_id", "embedding_provider_id VARCHAR(32)")
    _ensure_column("knowledge_bases", "embedding_model", "embedding_model VARCHAR(200) DEFAULT ''")
    _ensure_column("documents", "embedding_error", "embedding_error TEXT DEFAULT ''")
    # migrate legacy threshold 0.7 -> 0.1
    try:
        with engine.begin() as conn:
            conn.execute(text("UPDATE agent_kb_bindings SET similarity_threshold = 0.1 WHERE similarity_threshold = 0.7"))
    except Exception:  # noqa: BLE001
        pass
