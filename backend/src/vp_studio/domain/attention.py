"""Decides what the dashboard should say about a job. Pure functions, no I/O."""

from collections.abc import Sequence
from datetime import datetime
from statistics import median

from vp_studio.domain.enums import ACTIVE_JOB_STATUSES, Attention, JobStatus
from vp_studio.domain.models import Job

DELIVERED_STATUSES = frozenset({JobStatus.AWAITING_REVIEW, JobStatus.APPROVED})
_SLOW_FACTOR = 2.0  # a shot taking twice the median is an outlier
_MIN_PEERS = 3  # durations are only compared once this many shots were delivered


def processing_seconds(job: Job) -> float | None:
    """Time from pick-up by a worker to the end of the job."""
    if job.started_at is None or job.finished_at is None:
        return None
    return (job.finished_at - job.started_at).total_seconds()


def classify(
    job: Job,
    *,
    now: datetime,
    stall_after_seconds: float,
    quality_threshold: float,
    peer_durations: Sequence[float],
) -> Attention:
    """Map a job to one dashboard state.

    ``peer_durations`` are the processing times of the other delivered jobs.
    """
    if job.status in ACTIVE_JOB_STATUSES:
        return (
            Attention.STALLED
            if _is_stalled(job, now, stall_after_seconds)
            else Attention.IN_PROGRESS
        )

    if job.status is JobStatus.FAILED:
        checks_failed = any(not check.passed for check in job.qc_checks)
        return Attention.TECHNICAL_DECISION if checks_failed else Attention.BROKEN

    if job.status in DELIVERED_STATUSES and _is_outlier(job, quality_threshold, peer_durations):
        return Attention.OUTLIER

    if job.status in (JobStatus.AWAITING_REVIEW, JobStatus.KEYFRAME_REVIEW):
        return Attention.CREATIVE_DECISION
    return Attention.NONE


def _is_stalled(job: Job, now: datetime, stall_after_seconds: float) -> bool:
    if job.status is not JobStatus.RUNNING or job.last_progress_at is None:
        return False  # a queued job is waiting for a worker, which is normal
    return (now - job.last_progress_at).total_seconds() > stall_after_seconds


def _is_outlier(job: Job, quality_threshold: float, peer_durations: Sequence[float]) -> bool:
    if job.quality is not None and job.quality.value > quality_threshold:
        return True
    duration = processing_seconds(job)
    if duration is None or len(peer_durations) < _MIN_PEERS:
        return False
    return duration > _SLOW_FACTOR * median(peer_durations)
