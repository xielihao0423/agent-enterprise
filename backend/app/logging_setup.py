"""contextvars-based logging with simple sensitive-data redaction."""
from __future__ import annotations

import logging
import re
import sys
from contextvars import ContextVar

_ctx: dict[str, ContextVar[str]] = {
    k: ContextVar(k, default="")
    for k in ("request_id", "user_id", "session_id", "agent_id", "run_id", "kb_id", "document_id")
}

_REDACT = [
    re.compile(r"(sk-[A-Za-z0-9]{6,})"),
    re.compile(r"(Bearer\s+[A-Za-z0-9._\-]+)"),
    re.compile(r"((?:api_key|access_key|secret|token|password)\"?\s*[:=]\s*\"?)([^\s\",}]+)", re.I),
    re.compile(r"(AKLT[A-Za-z0-9]{6,}|AKIA[A-Za-z0-9]{6,})"),
]


def _redact(msg: str) -> str:
    out = msg
    for pat in _REDACT:
        if pat.groups >= 2:
            out = pat.sub(lambda m: m.group(1) + "***", out)
        else:
            out = pat.sub("***", out)
    return out


class _CtxFormatter(logging.Formatter):
    def format(self, record):  # noqa: A003
        parts = []
        for name, var in _ctx.items():
            val = var.get()
            if val:
                short = name.replace("_id", "")
                parts.append(f"[{short}={val}]")
        prefix = "".join(parts)
        record.msg_redacted = _redact(record.getMessage())
        line = f"{self.formatTime(record)} | {record.levelname} | {prefix} {record.msg_redacted}"
        if record.exc_info:
            line += "\n" + self.formatException(record.exc_info)
        return line


_configured = False


def setup_logging(level: str = "INFO") -> None:
    global _configured
    if _configured:
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_CtxFormatter())
    root = logging.getLogger("app")
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))
    root.propagate = False
    _configured = True


def get_logger(name: str = "app") -> logging.Logger:
    setup_logging()
    return logging.getLogger("app" if name == "app" else f"app.{name}")


def set_log_context(**kwargs: str) -> None:
    for k, v in kwargs.items():
        if k in _ctx:
            _ctx[k].set(v or "")


def copy_context_values() -> dict[str, str]:
    return {k: var.get() for k, var in _ctx.items()}


def restore_context_values(values: dict[str, str]) -> None:
    for k, v in values.items():
        if k in _ctx:
            _ctx[k].set(v or "")
