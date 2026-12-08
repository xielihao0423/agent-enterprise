import asyncio
from collections import defaultdict
from typing import Any


class EventBus:
    """Small in-process SSE fan-out. Events are never persisted here."""

    def __init__(self) -> None:
        self._queues: dict[int, set[asyncio.Queue]] = defaultdict(set)
        self._loops: dict[int, asyncio.AbstractEventLoop] = {}

    def subscribe(self, session_id: int) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=256)
        self._queues[session_id].add(queue)
        self._loops[id(queue)] = asyncio.get_running_loop()
        return queue

    def unsubscribe(self, session_id: int, queue: asyncio.Queue) -> None:
        self._queues[session_id].discard(queue)
        self._loops.pop(id(queue), None)
        if not self._queues[session_id]:
            self._queues.pop(session_id, None)

    async def publish(self, session_id: int, event: dict[str, Any]) -> None:
        for queue in list(self._queues.get(session_id, [])):
            queue.put_nowait(event)

    def publish_threadsafe(self, session_id: int, event: dict[str, Any]) -> None:
        """Publish from a worker thread to loops owning subscriber queues."""
        for queue in list(self._queues.get(session_id, [])):
            loop = self._loops.get(id(queue))
            if loop is None:
                continue
            loop.call_soon_threadsafe(queue.put_nowait, event)
