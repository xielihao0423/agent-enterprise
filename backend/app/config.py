"""Application settings loaded from environment variables and backend/.env."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", extra="ignore", case_sensitive=False)

    # basics
    DEBUG: bool = True
    API_PREFIX: str = "/api/v1"

    # database
    DATABASE_URL: str = f"sqlite:///{DATA_DIR / 'platform.db'}"

    # auth
    JWT_SECRET: str = "dev-secret-change-me-please-32chars-min"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 720
    ADMIN_USERNAME: str = "admin"
    ADMIN_PASSWORD: str = "admin123"
    ADMIN_DISPLAY_NAME: str = "平台管理员"

    # encryption
    ENCRYPTION_KEY: str = "dev-encryption-key-change-me"

    # runtime
    RUNTIME_ENGINE: str = "veadk"  # veadk / auto / native / fake
    REQUEST_TIMEOUT_SECONDS: int = 120
    MAX_CONTEXT_MESSAGES: int = 20

    # model endpoints
    ARK_BASE_URL: str = "https://ark.cn-beijing.volces.com/api/v3"
    OPENAI_BASE_URL: str = "https://api.openai.com/v1"
    DEFAULT_EMBEDDING_MODEL: str = "text-embedding-3-small"

    # files
    MAX_UPLOAD_MB: int = 30
    UPLOAD_DIR: str = str(DATA_DIR / "uploads")
    WORKSPACES_DIR: str = str(DATA_DIR / "workspaces")
    SKILLS_DIR: str = str(DATA_DIR / "skills")
    CHUNK_SIZE: int = 500
    CHUNK_OVERLAP: int = 80
    SSE_SNAPSHOT_MESSAGE_LIMIT: int = 200

    # memory
    MEMORY_RETRIEVAL_LIMIT: int = 5
    MEMORY_AUTO_WRITE: bool = True

    # sse
    SSE_ENABLED: bool = True
    SSE_HEARTBEAT_SECONDS: int = 15
    SSE_QUEUE_SIZE: int = 100
    SSE_RETRY_MS: int = 3000

    # skill
    SKILL_INSTALL_ENABLED: bool = False
    EXTERNAL_SKILLS_ENABLED: bool = True
    EXTERNAL_SKILL_DIRS: str = ""
    SKILL_LIBRARY_DIRS: str = (
        "~/.agents/skills,~/.claude/skills,~/.cursor/skills,~/.trae/skills,~/.codex/skills"
    )
    SKILL_URL_ALLOWED_DOMAINS: str = ""
    SKILL_URL_TIMEOUT_SECONDS: int = 10
    SKILL_URL_MAX_BYTES: int = 512 * 1024
    EXTERNAL_SKILL_MAX_SKILL_MD_BYTES: int = 512 * 1024
    EXTERNAL_SKILL_MAX_FILES: int = 500
    EXTERNAL_SKILL_MAX_BYTES: int = 10 * 1024 * 1024

    @property
    def upload_dir(self) -> Path:
        return Path(self.UPLOAD_DIR)

    @property
    def workspaces_dir(self) -> Path:
        return Path(self.WORKSPACES_DIR)

    @property
    def skills_dir(self) -> Path:
        return Path(self.SKILLS_DIR)


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
