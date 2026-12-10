"""Live updates over Server-Sent Events."""

import asyncio
import json
import time
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from vp_studio.api.deps import ContainerDep
from vp_studio.ports.event_bus import Event, EventBus

router = APIRouter(tags=["events"])

_HEARTBEAT_SECONDS = 5.0
# A named event, not a comment: the browser can then see it and notice when it stops, which
# is the only sign it gets when a proxy keeps the stream open after the server has gone.
_HEARTBEAT = "event: ping\ndata: {}\n\n"


def _format(event: Event) -> str:
    return f"event: {event.type.value}\ndata: {json.dumps(event.payload)}\n\n"


async def _stream(request: Request, bus: EventBus) -> AsyncIterator[str]:
    """Yield events as they happen, with a heartbeat so proxies keep the stream open.

    The heartbeat goes out every few seconds whatever else is sent. While a job runs,
    events follow each other without a pause, and a heartbeat that waited for a quiet
    moment would then never be sent.
    """
    yield _HEARTBEAT
    beat = time.monotonic()
    subscription = bus.subscribe()
    pending = asyncio.ensure_future(anext(subscription))
    try:
        while not await request.is_disconnected():
            due = max(0.0, beat + _HEARTBEAT_SECONDS - time.monotonic())
            done, _ = await asyncio.wait({pending}, timeout=due)
            if done:
                yield _format(pending.result())
                pending = asyncio.ensure_future(anext(subscription))
            if time.monotonic() - beat >= _HEARTBEAT_SECONDS:
                yield _HEARTBEAT
                beat = time.monotonic()
    finally:
        pending.cancel()
        await subscription.aclose()


@router.get("/events")
async def events(request: Request, container: ContainerDep) -> StreamingResponse:
    return StreamingResponse(
        _stream(request, container.events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
