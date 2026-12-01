"""Keeps every job's dashboard state current, including states that appear with time."""

import asyncio
import contextlib

from vp_studio.domain.attention import DELIVERED_STATUSES, classify, processing_seconds
from vp_studio.domain.enums import Attention
from vp_studio.domain.models import Job, utc_now
from vp_studio.ports.repositories import JobRepository
from vp_studio.services.notifier import Notifier

_CHECK_EVERY_SECONDS = 1.0


class AttentionPolicy:
    """Applies the dashboard rules with this installation's thresholds."""

    def __init__(
        self, jobs: JobRepository, stall_after_seconds: float, quality_threshold: float
    ) -> None:
        self._jobs = jobs
        self._stall_after_seconds = stall_after_seconds
        self._quality_threshold = quality_threshold

    def apply(self, job: Job) -> bool:
        """Update ``job.attention``. Returns True if it changed."""
        attention = self._classify(job)
        changed = attention is not job.attention
        job.attention = attention
        return changed

    def _classify(self, job: Job) -> Attention:
        peers = [
            seconds
            for other in self._jobs.list_all()
            if other.id != job.id and other.status in DELIVERED_STATUSES
            if (seconds := processing_seconds(other)) is not None
        ]
        return classify(
            job,
            now=utc_now(),
            stall_after_seconds=self._stall_after_seconds,
            quality_threshold=self._quality_threshold,
            peer_durations=peers,
        )


class AttentionMonitor:
    """Re-checks jobs on a timer. A stalled job sends no event, so someone has to look."""

    def __init__(self, policy: AttentionPolicy, jobs: JobRepository, notifier: Notifier) -> None:
        self._policy = policy
        self._jobs = jobs
        self._notifier = notifier
        self._task: asyncio.Task[None] | None = None

    def refresh(self) -> None:
        """Publish every job whose dashboard state changed since the last look."""
        for job in self._jobs.list_all():
            if self._policy.apply(job):
                self._notifier.job_updated(job)

    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._watch(), name="attention-monitor")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None

    async def _watch(self) -> None:
        while True:
            await asyncio.sleep(_CHECK_EVERY_SECONDS)
            self.refresh()
