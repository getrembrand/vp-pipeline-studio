"""Submitting shots, following jobs and reviewing results."""

import asyncio
from typing import Annotated

from fastapi import APIRouter, Query, Request, status
from fastapi.responses import FileResponse

from vp_studio.adapters.package.web_pictures import web_picture
from vp_studio.api.deps import JobServiceDep, TimelineServiceDep
from vp_studio.api.schemas import RestoreRequest, ReviewRequest, SubmitJobsRequest
from vp_studio.domain.models import Job, JobOptions

# These addresses carry the file's time of change, so the browser may keep the answer.
STAMPED = {"Cache-Control": "private, max-age=86400"}

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.get("", response_model=list[Job])
async def list_jobs(service: JobServiceDep) -> list[Job]:
    return service.list_jobs()


@router.post("", response_model=list[Job], status_code=status.HTTP_201_CREATED)
async def submit_jobs(body: SubmitJobsRequest, service: JobServiceDep) -> list[Job]:
    options = JobOptions(**body.model_dump(exclude={"clip_ids"}))
    return await service.submit(body.clip_ids, options)


@router.get("/{job_id}", response_model=Job)
async def get_job(job_id: str, service: JobServiceDep) -> Job:
    return service.get(job_id)


@router.post("/{job_id}/propagate", response_model=Job)
async def propagate_job(job_id: str, service: JobServiceDep) -> Job:
    """The keyframe is good: carry its look over the shot and take the result to V2."""
    return await service.propagate(job_id)


@router.put("/{job_id}/keyframe", response_model=Job)
async def replace_keyframe(
    job_id: str,
    request: Request,
    service: JobServiceDep,
    timeline: TimelineServiceDep,
    filename: Annotated[str, Query(min_length=1, max_length=255)],
    frame_index: Annotated[int | None, Query(ge=0)] = None,
) -> Job:
    """The keyframe is not good: use this path-traced still instead. The request body is
    the file. Without ``frame_index`` it is read from a timecode in the file name, and
    otherwise the still is taken to show the same frame as the keyframe it replaces."""
    job = service.waiting_for_keyframe(job_id)
    same_frame = job.keyframe.frame_index if job.keyframe else 0
    await timeline.import_keyframe(
        job.clip_id,
        filename,
        request.stream(),
        frame_index,
        default_frame=same_frame,
        while_waiting=True,
    )
    return await service.use_own_keyframe(job_id)


@router.get("/{job_id}/keyframe/file")
async def keyframe_file(job_id: str, service: JobServiceDep, full: bool = False) -> FileResponse:
    """The job's keyframe: a small copy for the screen, or the file itself with ``full``."""
    path = service.keyframe_file(job_id)
    if not full:
        path = await asyncio.to_thread(web_picture, path)
    return FileResponse(path, headers=STAMPED)


@router.post("/{job_id}/relight-foreground", response_model=Job)
async def relight_foreground(job_id: str, service: JobServiceDep) -> Job:
    """The background is good but the actors do not sit in it: relight the foreground."""
    return await service.relight_foreground(job_id)


@router.post("/{job_id}/cancel", response_model=Job)
async def cancel_job(job_id: str, service: JobServiceDep) -> Job:
    return await service.cancel(job_id)


@router.post("/{job_id}/retry", response_model=Job, status_code=status.HTTP_201_CREATED)
async def retry_job(job_id: str, service: JobServiceDep) -> Job:
    return await service.retry(job_id)


@router.post("/{job_id}/review", response_model=Job)
async def review_job(job_id: str, body: ReviewRequest, service: JobServiceDep) -> Job:
    return await service.review(job_id, body.decision, body.reviewer, body.note)


@router.post("/{job_id}/restore", response_model=Job)
async def restore_job(job_id: str, body: RestoreRequest, service: JobServiceDep) -> Job:
    """Put this version back on V2 in place of the one that is there now."""
    return await service.restore(job_id, body.restorer)
