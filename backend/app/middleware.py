"""Pure ASGI request context middleware (request id, access log, header write-back)."""
from __future__ import annotations

import time
import uuid

from app.logging_setup import get_logger, set_log_context


class RequestContextMiddleware:
    def __init__(self, app):
        self.app = app
        self.logger = get_logger("access")

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        req_id = ""
        if b"x-request-id" in headers:
            req_id = headers[b"x-request-id"].decode("latin-1")
        req_id = req_id or uuid.uuid4().hex[:16]
        scope.setdefault("state", {})
        scope["state"]["request_id"] = req_id
        set_log_context(request_id=req_id)

        start = time.perf_counter()
        is_stream = False

        async def send_wrapper(message):
            nonlocal is_stream
            if message["type"] == "http.response.start":
                raw_headers = message.setdefault("headers", [])
                raw_headers.append((b"x-request-id", req_id.encode("latin-1")))
                ctype = dict(raw_headers).get(b"content-type", b"")
                is_stream = b"text/event-stream" in ctype
                scope.setdefault("state", {})["stream"] = is_stream
                await send(message)
                latency = int((time.perf_counter() - start) * 1000)
                self.logger.info(
                    "%s %s %s %dms",
                    scope.get("method"),
                    scope.get("path"),
                    message.get("status"),
                    latency,
                )
            else:
                await send(message)

        await self.app(scope, receive, send_wrapper)
        set_log_context(request_id="")
