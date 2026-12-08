"""FastAPI entrypoint: lifespan, routers, static hosting, /health."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.errors import register_exception_handlers
from app.logging_setup import get_logger, setup_logging
from app.middleware import RequestContextMiddleware
from app.routers import (
    agents, auth, feishu_bots, knowledge_bases, memories, metrics, model_providers, role_files, sessions, skills, uploads,
)
from app.seed import seed
from app.services import session_events
from app.services.runtime import run_manager

logger = get_logger("main")


@asynccontextmanager
async def lifespan(app: FastAPI):
    setup_logging()
    session_events.bus.bind_loop(asyncio.get_running_loop())
    init_db()
    seed()
    run_manager.recover_stale_sessions()
    try:
        start_bots()
    except Exception as exc:  # noqa: BLE001
        logger.warning("start feishu bots failed: %s", exc)
    yield
    session_events.bus.shutdown()


def start_bots() -> None:
    from sqlalchemy import select

    from app.database import SessionLocal
    from app.models import FeishuBot
    from app.services.feishu import lc_manager

    db = SessionLocal()
    try:
        for b in db.execute(select(FeishuBot)).scalars():
            if b.connection_mode == "long_polling" and b.agent_id:
                lc_manager.start(b)
    finally:
        db.close()


app = FastAPI(title="Agent Enterprise Platform", version="1.0.0", lifespan=lifespan,
              docs_url="/docs", openapi_url="/openapi.json")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=False, allow_methods=["*"], allow_headers=["*"])
app.add_middleware(RequestContextMiddleware)
register_exception_handlers(app)

for r in (auth.router, agents.router, role_files.router, model_providers.router, skills.router,
          knowledge_bases.router, memories.router, feishu_bots.router, sessions.router, metrics.router, uploads.router):
    app.include_router(r, prefix=settings.API_PREFIX)


@app.get("/health")
def health():
    return {"status": "ok", "version": app.version}


settings.upload_dir.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(settings.upload_dir)), name="uploads")

_DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if (_DIST / "index.html").is_file():
    app.mount("/assets", StaticFiles(directory=str(_DIST / "assets")), name="assets")

    @app.get("/{full_path:path}")
    def spa(full_path: str):
        if full_path.startswith(("api/", "uploads/", "docs", "openapi.json", "health")):
            return FileResponse(str(_DIST / "index.html"), status_code=404)
        target = _DIST / full_path
        if full_path and target.is_file():
            return FileResponse(str(target))
        return FileResponse(str(_DIST / "index.html"))
else:
    @app.get("/")
    def root():
        return {"code": 0, "message": "success", "data": {"name": app.title, "version": app.version}}
