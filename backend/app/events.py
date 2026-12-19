"""In-process async event bus that fans events out to SSE subscribers.

Events are ephemeral (not persisted); the frontend consumes them to render a
live timeline. Durable state lives in SQLite.
"""
from __future__ import annotations

import asyncio
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class Event:
    type: str
    data: dict[str, Any] = field(default_factory=dict)
    ts: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())

    def sse(self) -> str:
        return f"event: {self.type}\ndata: {json.dumps({**self.data, 'ts': self.ts})}\n\n"


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[asyncio.Queue[Event], asyncio.AbstractEventLoop] = {}

    def subscribe(self) -> asyncio.Queue[Event]:
        q: asyncio.Queue[Event] = asyncio.Queue(maxsize=1000)
        self._subscribers[q] = asyncio.get_running_loop()
        return q

    def unsubscribe(self, q: asyncio.Queue[Event]) -> None:
        self._subscribers.pop(q, None)

    @staticmethod
    def _deliver(queue: asyncio.Queue[Event], event: Event) -> None:
        try:
            queue.put_nowait(event)
        except asyncio.QueueFull:
            pass  # The timeline is best effort. SQLite holds durable state.

    async def publish(self, event_type: str, **data: Any) -> None:
        self.publish_sync(event_type, **data)

    def publish_sync(self, event_type: str, **data: Any) -> None:
        """FastAPI sync handlers run in worker threads. Wake each SSE loop safely."""
        event = Event(type=event_type, data=data)
        for q, loop in self._subscribers.copy().items():
            try:
                loop.call_soon_threadsafe(self._deliver, q, event)
            except RuntimeError:
                if not loop.is_closed():
                    raise


bus = EventBus()
