"""The edit timeline and the producer's marks."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse

from vp_studio.adapters.package.web_pictures import web_picture
from vp_studio.api.deps import TimelineServiceDep
from vp_studio.api.schemas import KeyframeFrameRequest, MarkClipRequest
from vp_studio.domain.models import Clip, ClipInputs, ClipPreflight, Timeline

# These addresses carry the file's time of change, so the browser may keep the answer.
STAMPED = {"Cache-Control": "private, max-age=86400"}

router = APIRouter(prefix="/timeline", tags=["timeline"])


@router.get("", response_model=Timeline)
async def get_timeline(service: TimelineServiceDep) -> Timeline:
    return await service.get()


@router.post("/clips/{clip_id}/mark", response_model=Clip)
async def mark_clip(clip_id: str, body: MarkClipRequest, service: TimelineServiceDep) -> Clip:
    return await service.set_marked(clip_id, body.marked)


@router.get("/preflight", response_model=list[ClipPreflight])
async def preflight(service: TimelineServiceDep) -> list[ClipPreflight]:
    return await service.preflight()


@router.patch("/clips/{clip_id}/inputs", response_model=ClipPreflight)
async def set_clip_inputs(
    clip_id: str, body: ClipInputs, service: TimelineServiceDep
) -> ClipPreflight:
    return await service.set_inputs(clip_id, body)


@router.patch("/clips/{clip_id}/keyframe-frame", response_model=Clip)
async def choose_keyframe_frame(
    clip_id: str, body: KeyframeFrameRequest, service: TimelineServiceDep
) -> Clip:
    """Choose which frame of the shot TraceLift makes the keyframe from."""
    return await service.choose_keyframe_frame(clip_id, body.frame_index)


@router.get("/clips/{clip_id}/background-frame/{frame_index}")
async def background_frame(
    clip_id: str, frame_index: int, service: TimelineServiceDep
) -> FileResponse:
    """A small picture of one frame of the shot's original background video."""
    picture = await service.background_frame(clip_id, frame_index)
    return FileResponse(picture, headers={"Cache-Control": "private, max-age=3600"})


@router.put("/clips/{clip_id}/keyframe", response_model=ClipPreflight)
async def import_keyframe(
    clip_id: str,
    request: Request,
    service: TimelineServiceDep,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    frame_index: Annotated[int | None, Query(ge=0)] = None,
) -> ClipPreflight:
    """Import a path-traced still as the shot's keyframe. The request body is the file."""
    return await service.import_keyframe(clip_id, filename, request.stream(), frame_index)


@router.delete("/clips/{clip_id}/keyframe", response_model=ClipPreflight)
async def remove_keyframe(clip_id: str, service: TimelineServiceDep) -> ClipPreflight:
    return await service.remove_keyframe(clip_id)


@router.get("/clips/{clip_id}/keyframe/file")
async def keyframe_file(
    clip_id: str, service: TimelineServiceDep, full: bool = False
) -> FileResponse:
    """The shot's own still: a small copy for the screen, or the file itself with ``full``."""
    path = await service.keyframe_file(clip_id)
    if not full:
        path = await asyncio.to_thread(web_picture, path)
    return FileResponse(path, headers=STAMPED)
