"""Runs one job through every stage and keeps the job, the clip and clients in sync."""

import asyncio
import logging
from collections.abc import Sequence

from vp_studio.domain.enums import ClipStatus, JobStatus, StageStatus
from vp_studio.domain.errors import StageFailure, StageSkipped
from vp_studio.domain.models import Job, StageRun, Worker, utc_now
from vp_studio.domain.pipeline import STAGE_BY_KEY
from vp_studio.ports.progress import ProgressCallback
from vp_studio.ports.repositories import JobRepository
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.notifier import Notifier
from vp_studio.services.stages.base import Stage, StageContext
from vp_studio.services.worker_pool import WorkerPool

logger = logging.getLogger(__name__)


async def _ignore_progress(_progress: float, _message: str) -> None:
    """Placeholder reporter, replaced before each stage runs."""


class PipelineRunner:
    def __init__(
        self,
        stages: Sequence[Stage],
        jobs: JobRepository,
        resolve: ResolveGateway,
        workers: WorkerPool,
        notifier: Notifier,
    ) -> None:
        self._stages = stages
        self._jobs = jobs
        self._resolve = resolve
        self._workers = workers
        self._notifier = notifier

    async def run(self, job_id: str) -> None:
        """Entry point for a background task. Never raises."""
        job = self._jobs.get(job_id)
        try:
            async with self._workers.claim(job.id) as worker:
                await self._execute(job, worker)
        except asyncio.CancelledError:
            await self._stop(job, JobStatus.CANCELLED, "Cancelled by the user.")
        except Exception:  # last line of defence: a bug must not leave a job stuck
            logger.exception("Unexpected error while running job %s", job.id)
            await self._stop(job, JobStatus.FAILED, "Unexpected internal error. See server log.")

    # ------------------------------------------------------------------ internals

    async def _execute(self, job: Job, worker: Worker) -> None:
        timeline = await self._resolve.get_timeline()
        clip = await self._resolve.get_clip(job.clip_id)

        job.status, job.worker_id, job.started_at = JobStatus.RUNNING, worker.id, utc_now()
        job.log(f"Picked up by {worker.name}")
        await self._set_clip_status(job, ClipStatus.PROCESSING)
        self._notifier.job_updated(job)

        ctx = StageContext(job=job, clip=clip, fps=timeline.fps, report=_ignore_progress)
        for stage in self._stages:
            run = job.stage(stage.key)
            ctx.report = self._make_reporter(job, run)

            self._begin_stage(job, run)
            try:
                await stage.run(ctx)
            except StageSkipped as skipped:
                run.status, run.message, run.finished_at = (
                    StageStatus.SKIPPED,
                    str(skipped),
                    utc_now(),
                )
                job.log(f"Skipped: {skipped}", run.key)
                self._notifier.job_updated(job)
                continue
            except StageFailure as failure:
                run.status, run.message, run.finished_at = (
                    StageStatus.FAILED,
                    str(failure),
                    utc_now(),
                )
                await self._stop(job, JobStatus.FAILED, str(failure))
                return
            run.status, run.progress, run.finished_at = StageStatus.PASSED, 1.0, utc_now()
            self._notifier.job_updated(job)

        job.status, job.finished_at = JobStatus.AWAITING_REVIEW, utc_now()
        job.log("Result is on V2 and waiting for review")
        await self._set_clip_status(job, ClipStatus.IN_REVIEW)
        self._notifier.job_updated(job)

    def _begin_stage(self, job: Job, run: StageRun) -> None:
        run.status, run.started_at = StageStatus.RUNNING, utc_now()
        job.last_progress_at = run.started_at
        job.log(f"Started: {STAGE_BY_KEY[run.key].title}", run.key)
        self._notifier.job_updated(job)

    def _make_reporter(self, job: Job, run: StageRun) -> ProgressCallback:
        """Build the callback a stage uses to report progress on ``run``."""

        async def report(progress: float, message: str) -> None:
            run.progress = max(0.0, min(1.0, progress))
            job.last_progress_at = utc_now()
            if message and message != run.message:
                run.message = message
                if progress >= 1.0:
                    job.log(message, run.key)
            self._notifier.job_updated(job)

        return report

    async def _stop(self, job: Job, status: JobStatus, reason: str) -> None:
        """End a job early and hand the clip back to the producer as 'marked'."""
        for run in job.stages:
            if run.status is StageStatus.RUNNING:
                run.status, run.finished_at = StageStatus.FAILED, utc_now()
                run.message = run.message if status is JobStatus.FAILED else reason
            elif run.status is StageStatus.PENDING:
                run.status = StageStatus.SKIPPED

        job.status, job.error, job.finished_at = status, reason, utc_now()
        job.log(reason)
        await self._set_clip_status(job, ClipStatus.MARKED, note=reason)
        self._notifier.job_updated(job)

    async def _set_clip_status(self, job: Job, status: ClipStatus, note: str | None = None) -> None:
        await self._resolve.set_clip_status(job.clip_id, status, note)
        self._notifier.timeline_updated(await self._resolve.get_timeline())
