"""Port for pushing live updates to connected clients."""

from collections.abc import AsyncIterator
from enum import Enum
from typing import Any, Protocol

from pydantic import BaseModel


class EventType(str, Enum):
    JOB_UPDATED = "job.updated"
    TIMELINE_UPDATED = "timeline.updated"
    WORKERS_UPDATED = "workers.updated"
    RESET = "reset"


class Event(BaseModel):
    type: EventType
    payload: dict[str, Any]


class EventBus(Protocol):
    def publish(self, event: Event) -> None: ...

    def subscribe(self) -> AsyncIterator[Event]:
        """Yield events until the consumer stops iterating."""
        ...
