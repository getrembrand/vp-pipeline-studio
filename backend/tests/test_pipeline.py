"""End-to-end runs of the pipeline at service level, with the instant clock."""

import asyncio
from datetime import timedelta

import pytest

from tests.conftest import MARKED_CLIP, UNTOUCHED_CLIP
from vp_studio.container import Container
from vp_studio.domain.enums import (
    Attention,
    ClipStatus,
    FaultInjection,
    JobStatus,
    KeyframeSource,
    LightingMode,
    ReviewDecision,
    StageKey,
    StageStatus,
    TimeOfDay,
)
from vp_studio.domain.errors import InvalidStateError
from vp_studio.domain.models import Job, JobOptions

pytestmark = pytest.mark.anyio


async def run_job(container: Container, **options: object) -> Job:
    (job,) = await container.jobs.submit([MARKED_CLIP], JobOptions(**options))
    await container.jobs.wait_until_idle()
    return job


async def clip_status(container: Container, clip_id: str = MARKED_CLIP) -> ClipStatus:
    return (await container.timeline.get()).find_clip(clip_id).status


async def test_successful_job_lands_on_v2_and_waits_for_review(container: Container) -> None:
    job = await run_job(container)

    assert job.status is JobStatus.AWAITING_REVIEW
    # Every stage passed, except the optional foreground relight, which was not asked for.
    statuses = {stage.key: stage.status for stage in job.stages}
    assert statuses.pop(StageKey.RELIGHT_FOREGROUND) is StageStatus.SKIPPED
    assert set(statuses.values()) == {StageStatus.PASSED}
    assert job.output is not None and job.output.path.endswith("_v01_comp.mov")
    assert await clip_status(container) is ClipStatus.IN_REVIEW

    timeline = await container.timeline.get()
    (result,) = timeline.results
    original = timeline.find_clip(MARKED_CLIP)
    assert (result.start_frame, result.frame_count) == (original.start_frame, original.frame_count)


async def test_image_lora_keyframe_skips_path_tracing(container: Container) -> None:
    job = await run_job(container, keyframe_source=KeyframeSource.IMAGE_LORA)
    assert job.status is JobStatus.AWAITING_REVIEW
    assert "no path tracing" in job.stage(StageKey.KEYFRAME).message


async def test_short_model_output_is_caught_by_qc(container: Container) -> None:
    job = await run_job(container, fault=FaultInjection.SHORT_OUTPUT)

    assert job.status is JobStatus.FAILED
    assert job.stage(StageKey.QC).status is StageStatus.FAILED
    assert job.stage(StageKey.RECOMPOSITE).status is StageStatus.SKIPPED
    assert "Frame count: expected 125, got 124" in job.error
    assert (await container.timeline.get()).results == []
    assert await clip_status(container) is ClipStatus.MARKED


async def test_model_timeout_fails_the_propagate_stage(container: Container) -> None:
    job = await run_job(container, fault=FaultInjection.MODEL_TIMEOUT)
    assert job.status is JobStatus.FAILED
    assert job.stage(StageKey.PROPAGATE).status is StageStatus.FAILED
    assert job.stage(StageKey.QC).status is StageStatus.SKIPPED


async def test_retry_creates_a_clean_second_version(container: Container) -> None:
    failed = await run_job(container, fault=FaultInjection.SHORT_OUTPUT)
    retried = await container.jobs.retry(failed.id)
    await container.jobs.wait_until_idle()

    assert retried.version == 2
    assert retried.options.fault is FaultInjection.NONE
    assert retried.status is JobStatus.AWAITING_REVIEW


async def test_approve_turns_the_clip_green(container: Container) -> None:
    job = await run_job(container)
    await container.jobs.review(job.id, ReviewDecision.APPROVE, "Producer", None)
    assert job.status is JobStatus.APPROVED
    assert await clip_status(container) is ClipStatus.APPROVED


async def test_reject_needs_a_note_and_removes_the_result(container: Container) -> None:
    job = await run_job(container)
    with pytest.raises(InvalidStateError):
        await container.jobs.review(job.id, ReviewDecision.REJECT, "Producer", "  ")

    await container.jobs.review(job.id, ReviewDecision.REJECT, "Producer", "Trees too bright")
    assert job.status is JobStatus.REJECTED
    assert (await container.timeline.get()).results == []
    assert await clip_status(container) is ClipStatus.REJECTED


async def test_unmarked_clip_cannot_be_submitted(container: Container) -> None:
    with pytest.raises(InvalidStateError):
        await container.jobs.submit([UNTOUCHED_CLIP], JobOptions())


async def test_submission_is_all_or_nothing(container: Container) -> None:
    with pytest.raises(InvalidStateError):
        await container.jobs.submit([MARKED_CLIP, UNTOUCHED_CLIP], JobOptions())
    assert container.jobs.list_jobs() == []
    assert await clip_status(container) is ClipStatus.MARKED


async def test_marking_and_unmarking(container: Container) -> None:
    await container.timeline.set_marked(UNTOUCHED_CLIP, True)
    assert await clip_status(container, UNTOUCHED_CLIP) is ClipStatus.MARKED
    await container.timeline.set_marked(UNTOUCHED_CLIP, False)
    assert await clip_status(container, UNTOUCHED_CLIP) is ClipStatus.UNTOUCHED


async def test_workers_are_released_after_jobs(container: Container) -> None:
    await run_job(container)
    summary = await container.metrics.summary()
    assert summary.workers_busy == 0
    assert summary.jobs_awaiting_review == 1


async def test_reset_restores_the_seed(container: Container) -> None:
    await run_job(container)
    await container.jobs.reset()
    assert container.jobs.list_jobs() == []
    assert await clip_status(container) is ClipStatus.MARKED


async def test_foreground_relight_is_skipped_unless_asked_for(container: Container) -> None:
    job = await run_job(container)
    relight = job.stage(StageKey.RELIGHT_FOREGROUND)

    assert relight.status is StageStatus.SKIPPED
    assert relight.message and relight.message.startswith("Not switched on")
    assert job.stage(StageKey.RECOMPOSITE).message.startswith("Foreground composited")
    assert job.delivered
    assert job.quality is not None and 0 < job.quality.value < 0.15
    assert job.attention is Attention.CREATIVE_DECISION


async def test_panel_toggles_reach_the_recomposite(container: Container) -> None:
    job = await run_job(
        container,
        lighting=LightingMode.CHANGE,
        time_of_day=TimeOfDay.SUNSET,
        relight_foreground=True,
    )

    assert job.stage(StageKey.RELIGHT_FOREGROUND).status is StageStatus.PASSED
    assert job.stage(StageKey.RECOMPOSITE).message.startswith("Relit foreground")


async def test_dashboard_tells_a_failed_check_from_a_broken_job(container: Container) -> None:
    failed_check = await run_job(container, fault=FaultInjection.SHORT_OUTPUT)
    assert failed_check.attention is Attention.TECHNICAL_DECISION

    broken = await container.jobs.retry(failed_check.id)
    broken.options.fault = FaultInjection.MODEL_TIMEOUT
    await container.jobs.wait_until_idle()
    assert broken.attention is Attention.BROKEN


async def test_poor_quality_result_is_an_outlier(container: Container) -> None:
    job = await run_job(container, fault=FaultInjection.POOR_QUALITY)

    assert job.status is JobStatus.AWAITING_REVIEW
    assert job.attention is Attention.OUTLIER


async def test_job_without_progress_is_shown_as_stalled(container: Container) -> None:
    (job,) = await container.jobs.submit([MARKED_CLIP], JobOptions(fault=FaultInjection.STALL))
    while job.stage(StageKey.PROPAGATE).status is not StageStatus.RUNNING:
        await asyncio.sleep(0)
    job.last_progress_at -= timedelta(minutes=1)  # as if a minute passed without progress

    container.attention.refresh()
    assert job.attention is Attention.STALLED

    await container.jobs.cancel(job.id)
    assert job.status is JobStatus.CANCELLED and job.attention is Attention.NONE


async def test_success_criteria_are_reported(container: Container) -> None:
    job = await run_job(container)
    await container.jobs.review(job.id, ReviewDecision.APPROVE, "Producer", None)

    metrics = await container.metrics.summary()
    assert metrics.first_pass_acceptance_rate == 1.0
    assert metrics.average_quality_score == job.quality.value
    assert (
        metrics.estimated_gpu_minutes_per_shot == 6.3
    )  # 125 frames at 25 fps, path-traced keyframe
    assert metrics.estimated_cost_per_shot_usd is None  # no GPU price configured


async def test_shot_with_a_reported_score_shows_that_score(container: Container) -> None:
    """Rumah Bekasi shots carry the LPIPS figure from Rembrand's 12-clip comparison."""
    clip = next(clip for clip in (await container.timeline.get()).clips if clip.reported_quality)
    await container.timeline.set_marked(clip.id, True)

    (job,) = await container.jobs.submit([clip.id], JobOptions())
    await container.jobs.wait_until_idle()

    reported = clip.reported_quality
    assert reported is not None and job.quality is not None
    assert job.quality.simulated is False
    assert job.quality.value == reported.by_keyframe[job.options.keyframe_source]
    assert job.quality.baseline == reported.lumen


async def test_wrong_format_is_caught_by_qc(container: Container) -> None:
    job = await run_job(container, fault=FaultInjection.WRONG_FORMAT)

    assert job.status is JobStatus.FAILED
    failed = {check.key for check in job.qc_checks if not check.passed}
    assert failed == {"colourspace", "codec", "bit_depth"}
    assert (await container.timeline.get()).results == []


async def test_an_older_version_can_be_restored_to_v2(container: Container) -> None:
    first = await run_job(container)
    await container.jobs.review(first.id, ReviewDecision.REJECT, "Producer", "Too bright")
    second = await container.jobs.retry(first.id)
    await container.jobs.wait_until_idle()
    assert (first.version, second.version) == (1, 2)

    await container.jobs.restore(first.id, "Producer")

    (on_v2,) = (await container.timeline.get()).results
    assert on_v2.job_id == first.id
    assert first.status is JobStatus.AWAITING_REVIEW and first.review is None
    assert second.status is JobStatus.SUPERSEDED  # it can no longer be approved by mistake
    assert await clip_status(container) is ClipStatus.IN_REVIEW
    with pytest.raises(InvalidStateError):
        await container.jobs.review(second.id, ReviewDecision.APPROVE, "Producer", None)
    with pytest.raises(InvalidStateError):
        await container.jobs.restore(first.id, "Producer")  # already on V2


async def test_a_version_that_never_reached_v2_cannot_be_restored(container: Container) -> None:
    job = await run_job(container, fault=FaultInjection.SHORT_OUTPUT)
    assert not job.delivered
    with pytest.raises(InvalidStateError):
        await container.jobs.restore(job.id, "Producer")
