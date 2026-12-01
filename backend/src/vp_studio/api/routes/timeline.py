"""The edit timeline and the producer's marks."""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse

from vp_studio.api.deps import TimelineServiceDep
from vp_studio.api.schemas import MarkClipRequest
from vp_studio.domain.models import Clip, ClipInputs, ClipPreflight, Timeline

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
async def keyframe_file(clip_id: str, service: TimelineServiceDep) -> FileResponse:
    return FileResponse(await service.keyframe_file(clip_id))
