"""Unified error codes, ApiError, response wrappers, and exception handlers."""
from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

SUCCESS = 0
PARAM_ERROR = 1001
UNAUTHORIZED = 1002
FORBIDDEN = 1003
NOT_FOUND = 1004
STATE_CONFLICT = 1005
INTERNAL = 1500
MODEL_ERROR = 2001
SKILL_ERROR = 2002
KB_TIMEOUT = 2003
FEISHU_ERROR = 2004

_HTTP = {
    SUCCESS: 200,
    PARAM_ERROR: 400,
    UNAUTHORIZED: 401,
    FORBIDDEN: 403,
    NOT_FOUND: 404,
    STATE_CONFLICT: 409,
    INTERNAL: 500,
    MODEL_ERROR: 502,
    SKILL_ERROR: 500,
    KB_TIMEOUT: 504,
    FEISHU_ERROR: 503,
}


class ApiError(Exception):
    def __init__(self, code: int, message: str, data: Any = None, status_code: int | None = None):
        self.code = code
        self.message = message
        self.data = data
        self.status_code = status_code or _HTTP.get(code, 400)
        super().__init__(message)


def ok(data: Any = None, message: str = "success") -> dict:
    return {"code": SUCCESS, "message": message, "data": data}


def fail(code: int, message: str, data: Any = None) -> JSONResponse:
    return JSONResponse(
        status_code=_HTTP.get(code, 400),
        content={"code": code, "message": message, "data": data},
    )


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message, "data": exc.data},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation(request: Request, exc: RequestValidationError):
        parts = []
        for err in exc.errors():
            loc = ".".join(str(x) for x in err.get("loc", []) if x != "body")
            parts.append(f"{loc}: {err.get('msg')}" if loc else str(err.get("msg")))
        return JSONResponse(
            status_code=400,
            content={"code": PARAM_ERROR, "message": "参数校验失败：" + "; ".join(parts), "data": None},
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        import traceback

        from app.logging_setup import get_logger

        get_logger("app").error("unhandled exception: %s\n%s", exc, traceback.format_exc())
        return JSONResponse(status_code=500, content={"code": INTERNAL, "message": "服务器内部错误", "data": None})
