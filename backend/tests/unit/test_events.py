import asyncio

import pytest

from app.events import EventBus


@pytest.mark.asyncio
async def test_sync_worker_delivers_ordered_events_to_sse_loop():
    bus = EventBus()
    queue = bus.subscribe()

    def run():
        bus.publish_sync("run.started", run_id="demo")
        bus.publish_sync("run.completed", run_id="demo")

    await asyncio.to_thread(run)
    events = [await asyncio.wait_for(queue.get(), 1) for _ in range(2)]
    assert [e.type for e in events] == ["run.started", "run.completed"]
    assert all(e.data["run_id"] == "demo" for e in events)
    bus.unsubscribe(queue)
    await bus.publish("ignored")
    await asyncio.sleep(0)
    assert queue.empty()
