from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration. Secrets are always supplied by the environment."""

    model_config = SettingsConfigDict(env_prefix="AGENT_ENT_", env_file=".env", extra="ignore")

    app_name: str = "agent-ent"
    environment: Literal["development", "test", "production"] = "development"
    database_url: str = "sqlite:///./agent-ent.db"
    jwt_secret: str = "development-only-jwt-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 720
    encryption_key: str = "development-only-encryption-key-change-me"
    cors_origins: list[str] = ["http://localhost:5173"]
    shell_enabled: bool = False
    bootstrap_admin_password: str = "admin12345"
    bootstrap_user_password: str = "user12345"
    upload_dir: str = "./uploads"
    # Backward-compatible single-root override. When unset, ordered roots are used.
    skill_scan_root: str = ""
    skill_scan_roots: list[str] = [
        "~/.agents/skills",
        "~/.claude/skills",
        "~/.cursor/skills",
        "~/.trae/skills",
        "~/.codex/skills",
    ]
    skillhub_base_url: str = ""
    feishu_scan_url: str = ""
    veadk_app_name: str = "agent_ent"
    request_timeout_seconds: float = 20.0


@lru_cache
def get_settings() -> Settings:
    return Settings()


def effective_skill_scan_roots(settings: Settings) -> list[str]:
    """Resolve the legacy single-root setting while preserving ordered roots."""
    if settings.skill_scan_root:
        return [settings.skill_scan_root]
    return settings.skill_scan_roots


def validate_production_security(settings: Settings) -> None:
    """Fail closed in production when a security-critical value is unsafe."""
    if settings.environment != "production":
        return
    unsafe_secrets = {
        "jwt_secret": settings.jwt_secret,
        "encryption_key": settings.encryption_key,
    }
    for name, value in unsafe_secrets.items():
        if len(value) < 32 or "change-me" in value.lower() or "replace_with" in value.lower():
            raise RuntimeError(f"AGENT_ENT_{name.upper()} must be replaced with a secure value")
    if not settings.cors_origins or "*" in settings.cors_origins:
        raise RuntimeError("AGENT_ENT_CORS_ORIGINS must be an explicit allow-list")
    if settings.shell_enabled:
        raise RuntimeError("AGENT_ENT_SHELL_ENABLED must be false")
    for name, value in {
        "bootstrap_admin_password": settings.bootstrap_admin_password,
        "bootstrap_user_password": settings.bootstrap_user_password,
    }.items():
        if len(value) < 12 or "replace_with" in value.lower():
            raise RuntimeError(f"AGENT_ENT_{name.upper()} must be replaced with a strong value")
