"""Submitting shots, following jobs and reviewing results."""

from fastapi import APIRouter, status

from vp_studio.api.deps import JobServiceDep
from vp_studio.api.schemas import RestoreRequest, ReviewRequest, SubmitJobsRequest
from vp_studio.domain.models import Job, JobOptions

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
