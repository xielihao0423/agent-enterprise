import asyncio
import multiprocessing
import threading
from multiprocessing.queues import Queue
from typing import Any

from app.events import EventBus


class QueueEventBus:
    """Bridge child-process runtime events into the parent SSE bus."""

    def __init__(self, queue: Queue):
        self.queue = queue

    def publish_threadsafe(self, session_id: int, event: dict[str, Any]) -> None:
        self.queue.put({"session_id": session_id, **event})


def _run_feishu_bot(bot_id: int, event_queue: Queue) -> None:
    from lark_oapi.event.dispatcher_handler import EventDispatcherHandler
    from lark_oapi.ws import Client

    from app.config import get_settings
    from app.database import get_session_factory
    from app.models import FeishuBot, RequestLog
    from app.routers.feishu import _message_content, _process_feishu_message
    from app.runtime import VeadkRuntime
    from app.security import decrypt_secret

    settings = get_settings()
    factory = get_session_factory()
    with factory() as db:
        bot = db.get(FeishuBot, bot_id)
        if bot is None:
            return
        app_id = bot.app_id
        app_secret = decrypt_secret(bot.app_secret_encrypted, settings.encryption_key)
        verification_token = decrypt_secret(bot.verification_token_encrypted, settings.encryption_key) if bot.verification_token_encrypted else ""
        encrypt_key = decrypt_secret(bot.encrypt_key_encrypted, settings.encryption_key) if bot.encrypt_key_encrypted else ""
        bot_id_value = bot.id

    def on_message(event: Any) -> None:
        message = getattr(event.event, "message", None)
        if message is None:
            return
        chat_id = getattr(message, "chat_id", "")
        if not chat_id:
            return
        text, attachments = _message_content(
            {
                "content": getattr(message, "content", "{}"),
                "message_type": getattr(message, "message_type", "text"),
            }
        )

        def process_independent_loop() -> None:
            # lark invokes this callback inside its own running event loop.
            # asyncio.run() must execute on a fresh thread with its own loop and DB session.
            with factory() as db:
                try:
                    current_bot = db.get(FeishuBot, bot_id_value)
                    if current_bot is None or current_bot.agent_id is None:
                        return
                    asyncio.run(
                        _process_feishu_message(
                            db,
                            current_bot,
                            chat_id,
                            text,
                            attachments,
                            QueueEventBus(event_queue),
                            VeadkRuntime(settings),
                            settings,
                        )
                    )
                except Exception as exc:
                    db.add(
                        RequestLog(
                            method="FEISHU_WS",
                            path=f"/api/feishu/long-connection/{bot_id_value}",
                            status_code=502,
                            request_summary="feishu long connection event",
                            error_code=type(exc).__name__,
                        )
                    )
                    db.commit()
                    event_queue.put({"session_id": None, "type": "error", "code": "RUNTIME_ERROR", "message": "飞书长连接消息处理失败"})

        worker = threading.Thread(target=process_independent_loop, daemon=True, name=f"feishu-message-{bot_id_value}")
        worker.start()
        worker.join()

    handler = (
        EventDispatcherHandler.builder(encrypt_key, verification_token)
        .register_p2_im_message_receive_v1(on_message)
        .build()
    )
    client = Client(app_id=app_id, app_secret=app_secret, event_handler=handler)
    client.start()


class FeishuLongConnectionManager:
    """Starts isolated lark-oapi websocket workers and forwards their SSE events."""

    def __init__(self, bus: EventBus):
        self.bus = bus
        self._workers: dict[int, tuple[multiprocessing.process.BaseProcess, Queue, threading.Thread]] = {}

    def start_bot(self, bot_id: int) -> None:
        if bot_id in self._workers and self._workers[bot_id][0].is_alive():
            return
        context = multiprocessing.get_context("spawn")
        queue: Queue = context.Queue()
        process = context.Process(target=_run_feishu_bot, args=(bot_id, queue), daemon=True, name=f"feishu-ws-{bot_id}")

        def forward() -> None:
            while True:
                payload = queue.get()
                if payload is None:
                    break
                session_id = payload.pop("session_id", None)
                if session_id is None:
                    continue
                self.bus.publish_threadsafe(session_id, payload)

        thread = threading.Thread(target=forward, daemon=True, name=f"feishu-ws-forward-{bot_id}")
        process.start()
        thread.start()
        self._workers[bot_id] = (process, queue, thread)

    def stop_bot(self, bot_id: int) -> None:
        worker = self._workers.pop(bot_id, None)
        if worker is None:
            return
        process, _queue, thread = worker
        queue.put(None)
        process.terminate()
        process.join(timeout=5)
        thread.join(timeout=1)
        queue.close()
        queue.cancel_join_thread()

    def start_all(self, bot_ids: list[int]) -> None:
        for bot_id in bot_ids:
            self.start_bot(bot_id)

    def stop_all(self) -> None:
        for bot_id in list(self._workers):
            self.stop_bot(bot_id)
