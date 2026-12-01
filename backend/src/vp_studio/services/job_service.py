"""Use cases around jobs: submit, cancel, retry, review, reset."""

import asyncio

from vp_studio.domain.enums import (
    ACTIVE_JOB_STATUSES,
    SUBMITTABLE_CLIP_STATUSES,
    ClipStatus,
    FaultInjection,
    JobStatus,
    ReviewDecision,
)
from vp_studio.domain.errors import InvalidStateError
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

    async def cancel(self, job_id: str) -> Job:
        job = self._jobs.get(job_id)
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

        task = asyncio.create_task(self._runner.run(job.id), name=f"job-{job.id}")
        self._tasks[job.id] = task
        task.add_done_callback(lambda _task: self._tasks.pop(job.id, None))
        return job
