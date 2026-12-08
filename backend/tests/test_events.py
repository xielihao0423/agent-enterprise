import asyncio

from app.events import EventBus


def test_subscribe_and_publish():
    async def run():
        bus = EventBus()
        queue = bus.subscribe(1)
        await bus.publish(1, {"type": "status"})
        event = await queue.get()
        bus.unsubscribe(1, queue)
        assert event["type"] == "status"
    asyncio.run(run())


def test_unsubscribe_removes_queue():
    async def run():
        bus = EventBus()
        queue = bus.subscribe(1)
        bus.unsubscribe(1, queue)
        await bus.publish(1, {"type": "status"})
        assert queue.empty()
    asyncio.run(run())


def test_publish_to_other_session_is_isolated():
    async def run():
        bus = EventBus()
        queue_one = bus.subscribe(1)
        bus.subscribe(2)
        await bus.publish(1, {"type": "a"})
        assert await queue_one.get() == {"type": "a"}
        assert bus._queues[2]
    asyncio.run(run())


def test_threadsafe_publish_uses_event_loop():
    async def run():
        bus = EventBus()
        queue = bus.subscribe(3)
        bus.publish_threadsafe(3, {"type": "thread"})
        event = await queue.get()
        assert event["type"] == "thread"
    asyncio.run(run())


def test_event_payload_is_json_serializable():
    import json
    event = {"type": "message_draft", "message_id": "id", "content": "中文"}
    assert json.loads(json.dumps(event))["type"] == "message_draft"
