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
    assert "AGENT_ENT_SHELL_ENABLED=true" in env


def test_shell_defaults_to_enabled():
    assert Settings.model_fields["shell_enabled"].default is True


def test_production_allows_shell_when_other_security_settings_are_valid():
    settings = Settings(
        environment="production",
        jwt_secret="a" * 32,
        encryption_key="b" * 32,
        cors_origins=["https://agent-ent.example.com"],
        shell_enabled=True,
        bootstrap_admin_password="strong-admin-password",
        bootstrap_user_password="strong-user-password",
    )
    validate_production_security(settings)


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
