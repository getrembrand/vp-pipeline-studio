"""Read-only numbers for the dashboard."""

from pydantic import BaseModel

from vp_studio.config import Settings
from vp_studio.domain.attention import DELIVERED_STATUSES
from vp_studio.domain.enums import Attention, ClipStatus, JobStatus, WorkerStatus
from vp_studio.domain.estimates import estimate_gpu_seconds
from vp_studio.domain.models import Job, Timeline
from vp_studio.ports.repositories import JobRepository
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.worker_pool import WorkerPool

_REVIEWED = (JobStatus.APPROVED, JobStatus.REJECTED)


class Metrics(BaseModel):
    shots_total: int
    shots_marked: int
    shots_approved: int
    jobs_total: int
    jobs_queued: int
    jobs_running: int
    jobs_awaiting_review: int
    jobs_failed: int
    workers_busy: int
    workers_total: int
    average_processing_seconds: float | None
    approval_rate: float | None  # approved / reviewed, between 0 and 1
    # Whisper's success criteria (section 3 of the 11 Nov document).
    first_pass_acceptance_rate: float | None  # approved first versions / reviewed first versions
    average_turnaround_seconds: float | None  # send to delivery, including the queue
    average_quality_score: float | None  # lower is closer to the manual comp
    # Real-pipeline estimates from Rembrand-reported figures, not from the simulation.
    estimated_gpu_minutes_per_shot: float | None
    estimated_cost_per_shot_usd: float | None  # None until a GPU price is configured
    attention: dict[Attention, int]


class MetricsService:
    def __init__(
        self, jobs: JobRepository, resolve: ResolveGateway, workers: WorkerPool, settings: Settings
    ) -> None:
        self._jobs = jobs
        self._resolve = resolve
        self._workers = workers
        self._gpu_hourly_rate_usd = settings.gpu_hourly_rate_usd

    async def summary(self) -> Metrics:
        jobs = self._jobs.list_all()
        timeline = await self._resolve.get_timeline()
        clips = timeline.clips
        delivered = [job for job in jobs if job.status in DELIVERED_STATUSES]
        gpu_minutes = _estimated_gpu_minutes(delivered, timeline)
        rate = self._gpu_hourly_rate_usd
        workers = self._workers.all()
        reviewed = _count(jobs, *_REVIEWED)

        return Metrics(
            shots_total=len(clips),
            shots_marked=sum(clip.status is ClipStatus.MARKED for clip in clips),
            shots_approved=sum(clip.status is ClipStatus.APPROVED for clip in clips),
            jobs_total=len(jobs),
            jobs_queued=_count(jobs, JobStatus.QUEUED),
            jobs_running=_count(jobs, JobStatus.RUNNING),
            jobs_awaiting_review=_count(jobs, JobStatus.AWAITING_REVIEW),
            jobs_failed=_count(jobs, JobStatus.FAILED),
            workers_busy=sum(worker.status is WorkerStatus.BUSY for worker in workers),
            workers_total=len(workers),
            average_processing_seconds=_average_processing_seconds(jobs),
            approval_rate=_count(jobs, JobStatus.APPROVED) / reviewed if reviewed else None,
            first_pass_acceptance_rate=_first_pass_acceptance_rate(jobs),
            average_turnaround_seconds=_mean(
                [(job.finished_at - job.created_at).total_seconds() for job in delivered]
            ),
            average_quality_score=_mean([job.quality.value for job in delivered if job.quality]),
            estimated_gpu_minutes_per_shot=gpu_minutes,
            estimated_cost_per_shot_usd=(
                round(gpu_minutes / 60 * rate, 2) if gpu_minutes is not None and rate else None
            ),
            attention={state: sum(job.attention is state for job in jobs) for state in Attention},
        )


def _count(jobs: list[Job], *statuses: JobStatus) -> int:
    return sum(job.status in statuses for job in jobs)


def _average_processing_seconds(jobs: list[Job]) -> float | None:
    """Mean time from pick-up to delivery, over jobs that reached review."""
    durations = [
        (job.finished_at - job.started_at).total_seconds()
        for job in jobs
        if job.started_at
        and job.finished_at
        and job.output is not None
        and job.status in (JobStatus.AWAITING_REVIEW, *_REVIEWED)
    ]
    return sum(durations) / len(durations) if durations else None


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def _first_pass_acceptance_rate(jobs: list[Job]) -> float | None:
    """Share of shots approved on their first version, among first versions reviewed."""
    first_versions = [job for job in jobs if job.version == 1 and job.status in _REVIEWED]
    if not first_versions:
        return None
    return _count(first_versions, JobStatus.APPROVED) / len(first_versions)


def _estimated_gpu_minutes(delivered: list[Job], timeline: Timeline) -> float | None:
    seconds = [
        estimate_gpu_seconds(clip.frame_count, timeline.fps, job.options.keyframe_source)
        for job in delivered
        if (clip := timeline.find_clip(job.clip_id)) is not None
    ]
    mean = _mean(seconds)
    return round(mean / 60, 1) if mean is not None else None
