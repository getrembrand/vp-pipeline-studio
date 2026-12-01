"""In-process publish/subscribe. Each subscriber gets its own bounded queue."""

import asyncio
from collections.abc import AsyncIterator

from vp_studio.ports.event_bus import Event

_QUEUE_SIZE = 500


class InMemoryEventBus:
    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[Event]] = set()

    def publish(self, event: Event) -> None:
        for queue in self._subscribers:
            if queue.full():
                queue.get_nowait()  # drop the oldest; clients refetch on reconnect anyway
            queue.put_nowait(event)

    async def subscribe(self) -> AsyncIterator[Event]:
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=_QUEUE_SIZE)
        self._subscribers.add(queue)
        try:
            while True:
                yield await queue.get()
        finally:
            self._subscribers.discard(queue)
