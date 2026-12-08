"""In-process SSE event bus and event builders (single-worker only)."""
from __future__ import annotations

import asyncio
import threading
from typing import Any

SENTINEL = object()


class SessionSubscription:
    def __init__(self, session_id: str, maxsize: int = 100):
        self.session_id = session_id
        self.queue: asyncio.Queue = asyncio.Queue(maxsize=maxsize)
        self.closed = False


class SessionEventBus:
    def __init__(self) -> None:
        self._subs: dict[str, set[SessionSubscription]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._lock = threading.Lock()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self, session_id: str, maxsize: int = 100) -> SessionSubscription:
        sub = SessionSubscription(session_id, maxsize)
        with self._lock:
            self._subs.setdefault(session_id, set()).add(sub)
        return sub

    def unsubscribe(self, sub: SessionSubscription) -> None:
        with self._lock:
            subs = self._subs.get(sub.session_id)
            if subs:
                subs.discard(sub)
                if not subs:
                    self._subs.pop(sub.session_id, None)

    def _fanout(self, session_id: str, payload: dict) -> None:
        with self._lock:
            subs = list(self._subs.get(session_id, ()))
        for sub in subs:
            if sub.closed:
                continue
            try:
                sub.queue.put_nowait(payload)
            except asyncio.QueueFull:
                sub.closed = True
                while not sub.queue.empty():
                    sub.queue.get_nowait()
                sub.queue.put_nowait(build_event("error", {"code": "slow_client", "message": "客户端处理过慢，请重新连接获取快照"}))

    def publish_from_thread(self, session_id: str, payload: dict) -> None:
        loop = self._loop
        if loop is None:
            return
        try:
            loop.call_soon_threadsafe(self._fanout, session_id, payload)
        except RuntimeError:
            pass

    def publish(self, session_id: str, payload: dict) -> None:
        self._fanout(session_id, payload)

    def close_session(self, session_id: str) -> None:
        def _close():
            with self._lock:
                subs = list(self._subs.pop(session_id, set()))
            for sub in subs:
                sub.closed = True
                try:
                    sub.queue.put_nowait(build_event("deleted", {"session_id": session_id}))
                    sub.queue.put_nowait(SENTINEL)
                except asyncio.QueueFull:
                    pass
        loop = self._loop
        if loop and loop.is_running():
            loop.call_soon_threadsafe(_close)
        else:
            _close()

    def shutdown(self) -> None:
        with self._lock:
            allsubs = [s for subs in self._subs.values() for s in subs]
            self._subs.clear()
        for sub in allsubs:
            try:
                sub.queue.put_nowait(SENTINEL)
            except asyncio.QueueFull:
                pass


bus = SessionEventBus()


def build_event(event: str, data: dict) -> dict:
    return {"event": event, "data": data}


def snapshot_event(session: dict, messages: list[dict]) -> dict:
    return build_event("snapshot", {"session": session, "messages": messages})


def status_event(session: dict) -> dict:
    return build_event("status", {"type": "status", "session_id": session["id"], "session": session})


def stream_start_event(session_id: str, message: dict) -> dict:
    return build_event("stream_start", {"type": "stream_start", "session_id": session_id, "message": message})


def delta_event(session_id: str, message_id: str, delta: str, seq: int) -> dict:
    return build_event("delta", {"type": "delta", "session_id": session_id, "message_id": message_id,
                                 "delta": delta, "seq": seq})


def reasoning_delta_event(session_id: str, message_id: str, delta: str, seq: int) -> dict:
    return build_event("reasoning_delta", {"type": "reasoning_delta", "session_id": session_id,
                                           "message_id": message_id, "delta": delta, "seq": seq})


def tool_call_event(session_id: str, message_id: str, call: dict, seq: int) -> dict:
    return build_event("tool_call", {"type": "tool_call", "session_id": session_id,
                                     "message_id": message_id, "call": call, "seq": seq})


def message_event(session_id: str, message: dict) -> dict:
    return build_event("message", {"type": "message", "session_id": session_id, "message": message})


def ping_event() -> dict:
    import time
    return build_event("ping", {"ts": int(time.time() * 1000)})


def format_sse(evt: dict) -> str:
    import json
    data: Any = evt.get("data", {})
    return f"event: {evt['event']}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"
