"""Runs a job through its stages and keeps the job, the clip and clients in sync.

A job runs in up to three parts, each on a worker of its own:

1. ``run``      read the shot, find its layers, render Lumen, make the keyframe. In
                step-by-step mode the job then waits for a person to look at the keyframe.
2. ``resume``   propagate the look, check the result, composite, score, place it on V2.
3. ``relight``  optional, asked for after seeing the result: relight the foreground,
                composite again and replace the result on V2.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime
from pathlib import Path

from vp_studio.domain.enums import ClipStatus, JobStatus, KeyframeSource, StageKey, StageStatus
from vp_studio.domain.errors import StageFailure, StageSkipped
from vp_studio.domain.models import Clip, Job, Keyframe, StageDetail, StageRun, Worker, utc_now
from vp_studio.domain.pipeline import STAGE_BY_KEY
from vp_studio.ports.progress import ProgressCallback
from vp_studio.ports.repositories import JobRepository
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.keyframe_store import WEB_SUFFIXES
from vp_studio.services.notifier import Notifier
from vp_studio.services.stages.base import Stage, StageContext, name
from vp_studio.services.worker_pool import WorkerPool

logger = logging.getLogger(__name__)

_TO_KEYFRAME = (
    StageKey.INGEST,
    StageKey.LOCATE_LAYERS,
    StageKey.RENDER_LUMEN,
    StageKey.KEYFRAME,
)
_RELIGHT = (
    StageKey.RELIGHT_FOREGROUND,
    StageKey.RECOMPOSITE,
    StageKey.SCORE,
    StageKey.DELIVER,
)
_WAITING_FOR_KEYFRAME = "Keyframe ready. Waiting for you to propagate it or replace it."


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
        *,
        step_by_step: bool = False,
    ) -> None:
        self._stages = stages
        self._jobs = jobs
        self._resolve = resolve
        self._workers = workers
        self._notifier = notifier
        self._step_by_step = step_by_step
        # What each job's stages have produced so far, kept between its parts.
        self._contexts: dict[str, StageContext] = {}

    # ------------------------------------------------------------------ entry points

    async def run(self, job_id: str) -> None:
        """Start a job. Entry point for a background task. Never raises."""
        await self._guarded(self._jobs.get(job_id), self._start)

    async def resume(self, job_id: str) -> None:
        """Carry on from an accepted keyframe to V2. Never raises."""
        await self._guarded(self._jobs.get(job_id), self._propagate)

    async def relight(self, job_id: str) -> None:
        """Relight the foreground of a delivered result and deliver it again. Never raises."""
        job = self._jobs.get(job_id)
        try:
            async with self._workers.claim(job.id) as worker:
                await self._relight(job, worker)
        except asyncio.CancelledError:
            if job.status is not JobStatus.AWAITING_REVIEW:  # else it had not begun
                await self._stop(job, JobStatus.CANCELLED, "Cancelled by the user.")
        except Exception:
            logger.exception("Unexpected error while relighting job %s", job.id)
            await self._stop(job, JobStatus.FAILED, "Unexpected internal error. See server log.")

    async def abandon(self, job_id: str) -> None:
        """Cancel a job that is waiting for a person, so no task is running for it."""
        await self._stop(self._jobs.get(job_id), JobStatus.CANCELLED, "Cancelled by the user.")

    async def use_own_keyframe(self, job_id: str, clip: Clip) -> Job:
        """Replace a waiting job's keyframe with the still the user just gave the shot."""
        job, ctx = self._jobs.get(job_id), self._contexts[job_id]
        assert clip.keyframe_path is not None
        ctx.clip = clip
        ctx.keyframe = Keyframe(
            path=clip.keyframe_path,
            frame_index=clip.keyframe_frame,
            source=KeyframeSource.PATH_TRACED,
        )
        job.options = job.options.model_copy(update={"keyframe_source": KeyframeSource.PATH_TRACED})
        frame = f"frame {clip.keyframe_frame}, 0 to {clip.frame_count - 1}"
        run = job.stage(StageKey.KEYFRAME)
        run.message = f"Replaced with your own path-traced still ({frame})"
        run.details = [
            StageDetail(label="Keyframe", value=name(clip.keyframe_path)),
            StageDetail(label="Frame", value=frame.removeprefix("frame ")),
            StageDetail(label="Made by", value="Path tracer, imported by the user"),
        ]
        job.log(run.message, StageKey.KEYFRAME)
        self._publish_keyframe(job, ctx)
        self._notifier.job_updated(job)
        return job

    def has_context(self, job_id: str) -> bool:
        return job_id in self._contexts

    def forget(self, job_id: str | None = None) -> None:
        """Drop what is kept for one job, or for all of them."""
        if job_id is None:
            self._contexts.clear()
        else:
            self._contexts.pop(job_id, None)

    # ------------------------------------------------------------------ the three parts

    async def _guarded(self, job: Job, part: Callable[[Job, Worker], Awaitable[None]]) -> None:
        try:
            async with self._workers.claim(job.id) as worker:
                await part(job, worker)
        except asyncio.CancelledError:
            await self._stop(job, JobStatus.CANCELLED, "Cancelled by the user.")
        except Exception:  # last line of defence: a bug must not leave a job stuck
            logger.exception("Unexpected error while running job %s", job.id)
            await self._stop(job, JobStatus.FAILED, "Unexpected internal error. See server log.")

    async def _start(self, job: Job, worker: Worker) -> None:
        timeline = await self._resolve.get_timeline()
        clip = await self._resolve.get_clip(job.clip_id)

        job.status, job.worker_id, job.started_at = JobStatus.RUNNING, worker.id, utc_now()
        job.log(f"Picked up by {worker.name}")
        await self._set_clip_status(job, ClipStatus.PROCESSING)
        self._notifier.job_updated(job)

        ctx = StageContext(job=job, clip=clip, fps=timeline.fps, report=_ignore_progress)
        self._contexts[job.id] = ctx
        failure = await self._run_stages(job, ctx, _TO_KEYFRAME)
        if failure is not None:
            await self._stop(job, JobStatus.FAILED, failure)
            return
        self._publish_keyframe(job, ctx)

        if self._step_by_step:
            job.status, job.paused_at = JobStatus.KEYFRAME_REVIEW, utc_now()
            job.log(_WAITING_FOR_KEYFRAME)
            await self._set_clip_status(job, ClipStatus.PROCESSING, note=_WAITING_FOR_KEYFRAME)
            self._notifier.job_updated(job)
            return
        await self._to_v2(job, ctx)

    async def _propagate(self, job: Job, worker: Worker) -> None:
        ctx = self._contexts[job.id]
        self._take_up_again(job, worker, job.paused_at)
        job.log(f"Keyframe accepted. Picked up by {worker.name}")
        await self._set_clip_status(job, ClipStatus.PROCESSING)
        self._notifier.job_updated(job)
        await self._to_v2(job, ctx)

    async def _to_v2(self, job: Job, ctx: StageContext) -> None:
        rest = [stage.key for stage in self._stages if stage.key not in _TO_KEYFRAME]
        failure = await self._run_stages(job, ctx, rest)
        if failure is not None:
            await self._stop(job, JobStatus.FAILED, failure)
            return
        await self._wait_for_review(job, "Result is on V2 and waiting for review")

    async def _relight(self, job: Job, worker: Worker) -> None:
        """Run the foreground relight on a delivered result. If it fails, the result that
        is on V2 stays there and stays reviewable."""
        ctx = self._contexts[job.id]
        before = (
            [run.model_copy(deep=True) for run in job.stages],
            job.output,
            job.quality,
            job.options,
            ctx.layers,
            ctx.foreground_relit,
        )
        self._take_up_again(job, worker, job.finished_at)
        job.finished_at = None
        job.options = job.options.model_copy(update={"relight_foreground": True})
        for key in _RELIGHT:
            fresh = StageRun(key=key)
            job.stages[job.stages.index(job.stage(key))] = fresh
        job.log(f"Foreground relight asked for. Picked up by {worker.name}")
        await self._set_clip_status(job, ClipStatus.PROCESSING)
        self._notifier.job_updated(job)

        try:
            failure = await self._run_stages(job, ctx, _RELIGHT)
        except asyncio.CancelledError:
            failure = "Foreground relight cancelled by the user."
        if failure is None:
            await self._wait_for_review(
                job, "Result with the relit foreground is on V2 and waiting for review"
            )
            return

        failed = job.stage(StageKey.RELIGHT_FOREGROUND).model_copy(
            update={"status": StageStatus.FAILED, "message": failure, "finished_at": utc_now()}
        )
        stages, job.output, job.quality, job.options, ctx.layers, ctx.foreground_relit = before
        job.stages = [failed if run.key is StageKey.RELIGHT_FOREGROUND else run for run in stages]
        await self._wait_for_review(
            job, f"Foreground relight did not finish: {failure} The earlier result is still on V2"
        )

    # ------------------------------------------------------------------ internals

    async def _run_stages(
        self, job: Job, ctx: StageContext, keys: Sequence[StageKey]
    ) -> str | None:
        """Run the named stages in pipeline order. Returns why it stopped, or None."""
        for stage in self._stages:
            if stage.key not in keys:
                continue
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
                return str(failure)
            run.status, run.progress, run.finished_at = StageStatus.PASSED, 1.0, utc_now()
            self._notifier.job_updated(job)
        return None

    async def _wait_for_review(self, job: Job, message: str) -> None:
        job.status, job.finished_at = JobStatus.AWAITING_REVIEW, utc_now()
        job.log(message)
        await self._set_clip_status(job, ClipStatus.IN_REVIEW)
        self._notifier.job_updated(job)

    @staticmethod
    def _take_up_again(job: Job, worker: Worker, waited_since: datetime | None) -> None:
        """Back to work after waiting for a person. That wait is not processing time, so
        the start is moved forward by it."""
        now = utc_now()
        if job.started_at is not None and waited_since is not None:
            job.started_at += now - waited_since
        job.status, job.worker_id, job.paused_at = JobStatus.RUNNING, worker.id, None
        job.last_progress_at = now

    def _publish_keyframe(self, job: Job, ctx: StageContext) -> None:
        """Put the keyframe on the job, with a URL when a browser can show the file."""
        job.keyframe = keyframe = ctx.keyframe
        job.keyframe_url = None
        if keyframe is None:
            return
        path = Path(keyframe.path)
        if path.suffix.lower() in WEB_SUFFIXES and path.is_file():
            stamp = f"{int(path.stat().st_mtime)}-{len(job.logs)}"
            job.keyframe_url = f"/api/jobs/{job.id}/keyframe/file?v={stamp}"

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
        job.paused_at = None
        job.log(reason)
        self._contexts.pop(job.id, None)
        await self._set_clip_status(job, ClipStatus.MARKED, note=reason)
        self._notifier.job_updated(job)

    async def _set_clip_status(self, job: Job, status: ClipStatus, note: str | None = None) -> None:
        await self._resolve.set_clip_status(job.clip_id, status, note)
        self._notifier.timeline_updated(await self._resolve.get_timeline())
