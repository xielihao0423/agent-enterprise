from pathlib import Path

from app.config import Settings, validate_production_security


ROOT = Path(__file__).resolve().parents[2]


def test_requirements_pin_veadk():
    requirements = (ROOT / "backend/requirements.txt").read_text()
    assert "veadk-python==1.1.28" in requirements
    assert "SQLAlchemy==2.0.36" in requirements


def test_backend_dockerfile_exists():
    assert (ROOT / "backend/Dockerfile").is_file()


def test_frontend_dockerfile_exists():
    assert (ROOT / "frontend/Dockerfile").is_file()


def test_compose_uses_single_worker():
    compose = (ROOT / "docker-compose.yml").read_text()
    assert "workers 1" in compose or "--workers 1" in compose


def test_env_example_has_security_placeholders():
    env = (ROOT / ".env.example").read_text()
    assert "AGENT_ENT_JWT_SECRET=REPLACE_WITH" in env
    assert "AGENT_ENT_ENCRYPTION_KEY=REPLACE_WITH" in env
    assert "AGENT_ENT_SHELL_ENABLED=false" in env


def test_production_rejects_default_security():
    settings = Settings(
        environment="production",
        jwt_secret="development-only-jwt-secret-change-me",
        encryption_key="development-only-encryption-key-change-me",
        cors_origins=["*"],
        shell_enabled=True,
        bootstrap_admin_password="short",
        bootstrap_user_password="short",
    )
    try:
        validate_production_security(settings)
    except RuntimeError as exc:
        assert "JWT_SECRET" in str(exc)
    else:
        raise AssertionError("production security validation did not fail")
