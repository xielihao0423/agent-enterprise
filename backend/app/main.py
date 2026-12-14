import time
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings, validate_production_security
from app.database import get_engine, get_session_factory, init_db
from app.errors import APIError
from app.events import EventBus
from app.feishu_long_connection import FeishuLongConnectionManager
from app.feishu_registration import FeishuRegistrationManager
from app.feishu_user_authorization import FeishuUserAuthorizationManager
from app.models import FeishuBot, RequestLog
from app.routers import api_routers
from app.runtime import VeadkRuntime
from app.services import cleanup_legacy_preset_skills, seed_initial_users

app = FastAPI(
    title="agent-ent API",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)
settings = get_settings()
validate_production_security(settings)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
for router in api_routers:
    app.include_router(router)


def ensure_sqlite_columns() -> None:
    """Minimal SQLite startup migration for additive columns.

    PostgreSQL deployments should use their own migration process before the
    service starts. SQLite is the default deployment mode and needs this to
    keep existing data when capabilities/status columns are added.
    """
    from sqlalchemy import inspect, text

    engine = get_engine()
    if engine.dialect.name != "sqlite":
        return
    inspector = inspect(engine)
    migrations = {
        "models": {
            "capabilities": "ALTER TABLE models ADD COLUMN capabilities INTEGER NOT NULL DEFAULT 1",
            "llm_status": "ALTER TABLE models ADD COLUMN llm_status VARCHAR(20) NOT NULL DEFAULT 'untested'",
            "embedding_status": "ALTER TABLE models ADD COLUMN embedding_status VARCHAR(20) NOT NULL DEFAULT 'untested'",
        },
        "sessions": {
            "public_id": "ALTER TABLE sessions ADD COLUMN public_id VARCHAR(64)",
        },
        "execution_traces": {
            "public_id": "ALTER TABLE execution_traces ADD COLUMN public_id VARCHAR(64)",
        },
        "agents": {
            "public_id": "ALTER TABLE agents ADD COLUMN public_id VARCHAR(64)",
        },
        "messages": {
            "feishu_message_id": "ALTER TABLE messages ADD COLUMN feishu_message_id VARCHAR(128)",
        },
        "feishu_bots": {
            "binding_code": "ALTER TABLE feishu_bots ADD COLUMN binding_code VARCHAR(64)",
            "binding_payload": "ALTER TABLE feishu_bots ADD COLUMN binding_payload TEXT NOT NULL DEFAULT ''",
            "binding_expires_at": "ALTER TABLE feishu_bots ADD COLUMN binding_expires_at DATETIME",
            "user_access_token_encrypted": "ALTER TABLE feishu_bots ADD COLUMN user_access_token_encrypted TEXT NOT NULL DEFAULT ''",
            "user_refresh_token_encrypted": "ALTER TABLE feishu_bots ADD COLUMN user_refresh_token_encrypted TEXT NOT NULL DEFAULT ''",
            "user_access_token_expires_at": "ALTER TABLE feishu_bots ADD COLUMN user_access_token_expires_at DATETIME",
            "user_refresh_token_expires_at": "ALTER TABLE feishu_bots ADD COLUMN user_refresh_token_expires_at DATETIME",
            "user_token_scope": "ALTER TABLE feishu_bots ADD COLUMN user_token_scope TEXT NOT NULL DEFAULT ''",
            "user_authorization_status": "ALTER TABLE feishu_bots ADD COLUMN user_authorization_status VARCHAR(20) NOT NULL DEFAULT 'not_authorized'",
            "user_authorization_detail": "ALTER TABLE feishu_bots ADD COLUMN user_authorization_detail VARCHAR(500) NOT NULL DEFAULT ''",
        },
    }
    with engine.begin() as connection:
        for table, columns in migrations.items():
            existing = {column["name"] for column in inspector.get_columns(table)}
            for column, statement in columns.items():
                if column not in existing:
                    connection.execute(text(statement))
        import uuid

        for table, prefix in (("agents", "ag"), ("sessions", "sess"), ("execution_traces", "trace")):
            rows = connection.execute(text(f"SELECT id FROM {table} WHERE public_id IS NULL OR public_id = ''")).all()
            for row in rows:
                connection.execute(
                    text(f"UPDATE {table} SET public_id = :public_id WHERE id = :id"),
                    {"public_id": f"{prefix}_{uuid.uuid4().hex[:20]}", "id": row.id},
                )
            connection.execute(text(f"CREATE UNIQUE INDEX IF NOT EXISTS ix_{table}_public_id ON {table} (public_id)"))
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_feishu_bots_binding_code ON feishu_bots (binding_code)"))
        # Feishu om_ ids are unique per user message; NULL (web/legacy rows) never conflicts.
        connection.execute(text("CREATE UNIQUE INDEX IF NOT EXISTS ix_messages_feishu_message_id ON messages (feishu_message_id)"))


@app.on_event("startup")
def startup() -> None:
    init_db()
    ensure_sqlite_columns()
    factory = get_session_factory()
    with factory() as db:
        seed_initial_users(db, settings)
        cleanup_legacy_preset_skills(db)
    app.state.event_bus = EventBus()
    app.state.runtime = VeadkRuntime(settings)
    app.state.feishu_long_connections = FeishuLongConnectionManager(app.state.event_bus)
    app.state.feishu_registrations = FeishuRegistrationManager()
    app.state.feishu_user_authorizations = FeishuUserAuthorizationManager()
    with factory() as db:
        interrupted_authorizations = db.scalars(select(FeishuBot).where(FeishuBot.user_authorization_status == "authorizing")).all()
        for bot in interrupted_authorizations:
            bot.user_authorization_status = "authorized" if bot.user_access_token_encrypted else "not_authorized"
            bot.user_authorization_detail = "服务重启中断了授权，请重新发起" if not bot.user_access_token_encrypted else ""
        if interrupted_authorizations:
            db.commit()
        long_connection_ids = db.scalars(select(FeishuBot.id).where(FeishuBot.mode == "long_connection")).all()
    app.state.feishu_long_connections.start_all(long_connection_ids)


@app.on_event("shutdown")
def shutdown() -> None:
    manager = getattr(app.state, "feishu_long_connections", None)
    if manager is not None:
        manager.stop_all()
    registrations = getattr(app.state, "feishu_registrations", None)
    if registrations is not None:
        registrations.cancel_all()
    user_authorizations = getattr(app.state, "feishu_user_authorizations", None)
    if user_authorizations is not None:
        user_authorizations.cancel_all()


@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = int((time.perf_counter() - started) * 1000)
    response.headers["X-Process-Time-Ms"] = str(duration_ms)
    if request.url.path not in {"/health", "/ping", "/api/docs", "/api/openapi.json"} and not request.url.path.endswith("/sse"):
        try:
            factory = get_session_factory()
            with factory() as db:
                db.add(
                    RequestLog(
                        method=request.method,
                        path=request.url.path,
                        status_code=response.status_code,
                        duration_ms=duration_ms,
                        request_summary=f"{request.method} {request.url.path}",
                        error_code=response.headers.get("X-Error-Code", ""),
                    )
                )
                db.commit()
        except Exception:
            pass
    return response


def error_response(code: str, message: str, status_code: int, detail: str | None = None) -> JSONResponse:
    body = {"error": {"code": code, "message": message}}
    if detail:
        body["error"]["detail"] = detail
    response = JSONResponse(status_code=status_code, content=body)
    response.headers["X-Error-Code"] = code
    return response


@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    return error_response(exc.code, exc.message, exc.status_code, exc.detail)


@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    if isinstance(exc.detail, dict):
        code = exc.detail.get("code", "INTERNAL_ERROR")
        message = exc.detail.get("message", str(exc.detail))
        detail = exc.detail.get("detail")
    else:
        code = "INTERNAL_ERROR" if exc.status_code >= 500 else "REQUEST_ERROR"
        message = str(exc.detail)
        detail = None
    return error_response(code, message, exc.status_code, detail)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return error_response("VALIDATION_ERROR", "请求参数校验失败", 422, str(exc.errors()))


@app.exception_handler(Exception)
async def unexpected_exception_handler(request: Request, exc: Exception):
    return error_response("INTERNAL_ERROR", "服务器内部错误", 500, str(exc))


@app.get("/health")
@app.get("/ping")
def health():
    return {"status": "ok", "engine": "veadk", "shell_enabled": settings.shell_enabled}
