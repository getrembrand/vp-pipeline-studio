"""Live updates over Server-Sent Events."""

import asyncio
import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from vp_studio.api.deps import ContainerDep
from vp_studio.ports.event_bus import Event, EventBus

router = APIRouter(tags=["events"])

_HEARTBEAT_SECONDS = 15.0
_HEARTBEAT = ": keep-alive\n\n"


def _format(event: Event) -> str:
    return f"event: {event.type.value}\ndata: {json.dumps(event.payload)}\n\n"


async def _stream(request: Request, bus: EventBus) -> AsyncIterator[str]:
    """Yield events as they happen, with a heartbeat so proxies keep the stream open."""
    yield _HEARTBEAT
    subscription = bus.subscribe()
    pending = asyncio.ensure_future(anext(subscription))
    try:
        while not await request.is_disconnected():
            done, _ = await asyncio.wait({pending}, timeout=_HEARTBEAT_SECONDS)
            if not done:
                yield _HEARTBEAT
                continue
            yield _format(pending.result())
            pending = asyncio.ensure_future(anext(subscription))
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
