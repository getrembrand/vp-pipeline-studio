"""Use cases around jobs: submit, the steps a person decides, cancel, retry, review, reset."""

import asyncio
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

from vp_studio.domain.enums import (
    ACTIVE_JOB_STATUSES,
    SUBMITTABLE_CLIP_STATUSES,
    ClipStatus,
    FaultInjection,
    JobStatus,
    ReviewDecision,
    StageKey,
    StageStatus,
)
from vp_studio.domain.errors import InvalidStateError, NotFoundError
from vp_studio.domain.models import Clip, Job, JobOptions, Review, StageRun
from vp_studio.domain.pipeline import PIPELINE
from vp_studio.ports.repositories import JobRepository
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services import preflight
from vp_studio.services.notifier import Notifier
from vp_studio.services.pipeline_runner import PipelineRunner

_RETRYABLE = frozenset({JobStatus.FAILED, JobStatus.CANCELLED, JobStatus.REJECTED})
_BUSY_CLIP_STATUSES = frozenset({ClipStatus.QUEUED, ClipStatus.PROCESSING})


class JobService:
    def __init__(
        self,
        jobs: JobRepository,
        resolve: ResolveGateway,
        runner: PipelineRunner,
        notifier: Notifier,
    ) -> None:
        self._jobs = jobs
        self._resolve = resolve
        self._runner = runner
        self._notifier = notifier
        self._tasks: dict[str, asyncio.Task[None]] = {}

    # --------------------------------------------------------------------- queries

    def list_jobs(self) -> list[Job]:
        return self._jobs.list_all()

    def get(self, job_id: str) -> Job:
        return self._jobs.get(job_id)

    # -------------------------------------------------------------------- commands

    async def submit(self, clip_ids: list[str], options: JobOptions) -> list[Job]:
        """Queue one job per clip. Either every clip is accepted or none is."""
        if not clip_ids:
            raise InvalidStateError("Select at least one marked shot to send.")

        timeline = await self._resolve.get_timeline()
        clips = [await self._resolve.get_clip(clip_id) for clip_id in dict.fromkeys(clip_ids)]
        for clip in clips:
            self._ensure_submittable(clip)
            missing = preflight.check_clip(timeline, clip).missing_for(options.keyframe_source)
            if missing:
                raise InvalidStateError(
                    f"{clip.name} cannot be sent yet. Missing: {', '.join(missing).lower()}."
                )

        jobs = [await self._enqueue(clip, options) for clip in clips]
        self._notifier.timeline_updated(await self._resolve.get_timeline())
        return jobs

    # ------------------------------------------------- the steps a person decides

    def waiting_for_keyframe(self, job_id: str) -> Job:
        """The job, if it is waiting for a decision on its keyframe. Raises otherwise."""
        job = self._jobs.get(job_id)
        if job.status is not JobStatus.KEYFRAME_REVIEW or not self._runner.has_context(job_id):
            raise InvalidStateError(
                f"Job is '{job.status.value}', not waiting for a decision on its keyframe."
            )
        return job

    async def propagate(self, job_id: str) -> Job:
        """The keyframe is good: carry its look over the shot and take the result to V2."""
        job = self.waiting_for_keyframe(job_id)
        job.status = JobStatus.QUEUED  # until a worker is free
        self._notifier.job_updated(job)
        self._start_task(job, self._runner.resume(job.id))
        return job

    async def use_own_keyframe(self, job_id: str) -> Job:
        """The keyframe is not good: use the still the user just gave the shot instead.
        The job keeps waiting, now showing that still."""
        job = self.waiting_for_keyframe(job_id)
        clip = await self._resolve.get_clip(job.clip_id)
        if not clip.keyframe_path:
            raise InvalidStateError(f"{clip.name} has no path-traced still to use.")
        return await self._runner.use_own_keyframe(job_id, clip)

    async def relight_foreground(self, job_id: str) -> Job:
        """The background is good but the actors do not sit in it: relight the foreground
        and put the new composite on V2 in place of this one."""
        job = self._jobs.get(job_id)
        if job.status is not JobStatus.AWAITING_REVIEW:
            raise InvalidStateError(
                f"Job is '{job.status.value}'. The foreground can be relit while a result "
                "is waiting for review."
            )
        if not self._runner.has_context(job_id):
            raise InvalidStateError(
                "This version was reviewed before and then restored, so its working files "
                "are no longer kept. Send the shot again to relight its foreground."
            )
        if job.stage(StageKey.RELIGHT_FOREGROUND).status is StageStatus.PASSED:
            raise InvalidStateError("The foreground of this result is already relit.")
        timeline = await self._resolve.get_timeline()
        if not any(result.job_id == job.id for result in timeline.results):
            raise InvalidStateError("This version is not the one on V2.")
        self._start_task(job, self._runner.relight(job.id))
        return job

    def keyframe_file(self, job_id: str) -> Path:
        job = self._jobs.get(job_id)
        path = Path(job.keyframe.path) if job.keyframe else None
        if path is None or not path.is_file():
            raise NotFoundError(f"{job.clip_name} has no keyframe file yet.")
        return path

    async def cancel(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
        if job.status is JobStatus.KEYFRAME_REVIEW:
            await self._runner.abandon(job_id)
            self._notifier.timeline_updated(await self._resolve.get_timeline())
            return job
        task = self._tasks.get(job_id)
        if job.status not in ACTIVE_JOB_STATUSES or task is None:
            raise InvalidStateError(f"Job is '{job.status.value}' and can no longer be cancelled.")
        task.cancel()
        await asyncio.wait([task])
        return job

    async def retry(self, job_id: str) -> Job:
        """Start a fresh job for the same shot, without any injected fault."""
        previous = self._jobs.get(job_id)
        if previous.status not in _RETRYABLE:
            raise InvalidStateError(f"Job is '{previous.status.value}' and cannot be retried.")
        options = previous.options.model_copy(update={"fault": FaultInjection.NONE})
        (job,) = await self.submit([previous.clip_id], options)
        return job

    async def review(
        self, job_id: str, decision: ReviewDecision, reviewer: str, note: str | None
    ) -> Job:
        job = self._jobs.get(job_id)
        if job.status is not JobStatus.AWAITING_REVIEW:
            raise InvalidStateError(f"Job is '{job.status.value}', not waiting for review.")
        if decision is ReviewDecision.REJECT and not (note and note.strip()):
            raise InvalidStateError("Please say what needs to change when rejecting a result.")

        job.review = Review(decision=decision, reviewer=reviewer, note=note)
        if decision is ReviewDecision.APPROVE:
            job.status = JobStatus.APPROVED
            job.log(f"Approved by {reviewer}")
            await self._resolve.set_clip_status(job.clip_id, ClipStatus.APPROVED)
        else:
            job.status = JobStatus.REJECTED
            job.log(f"Rejected by {reviewer}: {note}")
            await self._resolve.remove_result(job.clip_id)
            await self._resolve.set_clip_status(job.clip_id, ClipStatus.REJECTED, note)

        self._runner.forget(job.id)  # reviewed: nothing more is run for this version
        self._notifier.job_updated(job)
        self._notifier.timeline_updated(await self._resolve.get_timeline())
        return job

    async def restore(self, job_id: str, restorer: str) -> Job:
        """Put an earlier version back on V2. It then waits for a fresh review."""
        job = self._jobs.get(job_id)
        if not job.delivered or job.output is None:
            raise InvalidStateError("This version never reached V2, so it cannot be restored.")

        clip = await self._resolve.get_clip(job.clip_id)
        if clip.status in _BUSY_CLIP_STATUSES:
            raise InvalidStateError(
                f"{clip.name} is '{clip.status.value}'. Wait for that job or cancel it first."
            )

        timeline = await self._resolve.get_timeline()
        on_v2 = next((result for result in timeline.results if result.clip_id == clip.id), None)
        if on_v2 is not None and on_v2.job_id == job.id:
            raise InvalidStateError(f"v{job.version:02d} is already on V2.")
        if on_v2 is not None:
            self._supersede(on_v2.job_id, replaced_by=job)

        await self._resolve.place_result(clip, job.output, job.id, job.version)
        if job.review is not None:
            verdict = "approved" if job.review.decision is ReviewDecision.APPROVE else "sent back"
            job.log(f"Earlier review ({verdict} by {job.review.reviewer}) no longer applies")
        job.status, job.review = JobStatus.AWAITING_REVIEW, None
        job.log(f"Restored to V2 by {restorer}")
        await self._resolve.set_clip_status(clip.id, ClipStatus.IN_REVIEW)

        self._notifier.job_updated(job)
        self._notifier.timeline_updated(await self._resolve.get_timeline())
        return job

    async def clear(self) -> None:
        """Stop every job and forget them all. The timeline is left as it is."""
        await self.shutdown()
        self._jobs.clear()
        self._runner.forget()

    async def reset(self) -> None:
        """Stop everything and restore the demo to its initial state."""
        await self.clear()
        await self._resolve.reset()
        self._notifier.reset()

    async def wait_until_idle(self) -> None:
        """Block until every queued or running job has finished."""
        while self._tasks:
            await asyncio.wait(list(self._tasks.values()))

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)

    # ------------------------------------------------------------------- internals

    def _supersede(self, job_id: str, replaced_by: Job) -> None:
        """A version taken off V2 before anyone reviewed it can no longer be reviewed."""
        displaced = self._jobs.get(job_id)
        if displaced.status is not JobStatus.AWAITING_REVIEW:
            return  # an approved version keeps its review as history
        displaced.status = JobStatus.SUPERSEDED
        displaced.log(f"Taken off V2 before review: v{replaced_by.version:02d} was restored")
        self._notifier.job_updated(displaced)

    def _ensure_submittable(self, clip: Clip) -> None:
        if clip.status not in SUBMITTABLE_CLIP_STATUSES:
            raise InvalidStateError(
                f"{clip.name} is '{clip.status.value}'. Only marked or rejected shots can be sent."
            )

    async def _enqueue(self, clip: Clip, options: JobOptions) -> Job:
        job = Job(
            clip_id=clip.id,
            clip_name=clip.name,
            version=len(self._jobs.list_for_clip(clip.id)) + 1,
            options=options,
            stages=[StageRun(key=stage.key) for stage in PIPELINE],
        )
        job.log(f"Job created for {clip.name} (v{job.version:02d})")
        self._jobs.add(job)
        await self._resolve.set_clip_status(clip.id, ClipStatus.QUEUED)
        self._notifier.job_updated(job)

        self._start_task(job, self._runner.run(job.id))
        return job

    def _start_task(self, job: Job, work: Coroutine[Any, Any, None]) -> None:
        task = asyncio.create_task(work, name=f"job-{job.id}")
        self._tasks[job.id] = task

        def done(finished: asyncio.Task[None]) -> None:
            if self._tasks.get(job.id) is finished:
                del self._tasks[job.id]

        task.add_done_callback(done)
