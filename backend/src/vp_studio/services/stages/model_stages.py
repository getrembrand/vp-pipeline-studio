"""The stages that call the relight model, and the checks on what it returns."""

import time

from vp_studio.domain.enums import StageKey
from vp_studio.domain.errors import StageFailure
from vp_studio.ports.model_client import (
    PROPAGATION_MODEL_NAME,
    PropagationRequest,
    RelightModelClient,
)
from vp_studio.ports.quality_scorer import QualityScorer
from vp_studio.services import qc
from vp_studio.services.result_previews import ResultPreviews
from vp_studio.services.stages.base import StageContext, name

_OUTPUT_ROOT = "/mnt/nas/pipeline/out"
# The label of the measured time the propagation took, among the stage's details.
PROCESSING_TIME = "Processing time"


class PropagateStage:
    key = StageKey.PROPAGATE

    def __init__(self, model: RelightModelClient, previews: ResultPreviews | None = None) -> None:
        self._model = model
        self._previews = previews

    async def run(self, ctx: StageContext) -> None:
        renders = ctx.require(ctx.renders, "Lumen render")
        keyframe = ctx.require(ctx.keyframe, "keyframe")
        clip, job = ctx.clip, ctx.job

        request = PropagationRequest(
            job_id=job.id,
            shot=clip.name,
            keyframe=keyframe,
            background_video=renders.lumen,
            start_frame=clip.start_frame,
            frame_count=clip.frame_count,
            fps=ctx.fps,
            resolution=clip.resolution,
            colourspace=clip.colourspace,
            codec=clip.codec,
            bit_depth=clip.bit_depth,
            output_path=f"{_OUTPUT_ROOT}/{clip.name}_v{job.version:02d}_bg.mov",
            reference_output=clip.model_output_path,
            needs_real_output=clip.real_footage and not clip.model_output_path,
            source_timecode=clip.source_timecode,
            debug_fault=job.options.fault,
        )
        given = [
            ("Keyframe", f"{name(keyframe.path)}, frame {keyframe.frame_index}"),
            ("Original background video", name(renders.lumen)),
            ("Made by", PROPAGATION_MODEL_NAME),
            ("Deliver as", f"{clip.resolution}, {clip.codec}, {clip.bit_depth}-bit, {ctx.fps} fps"),
        ]
        ctx.show(StageKey.PROPAGATE, given)
        started = time.monotonic()
        ctx.background = await self._model.propagate(request, ctx.report)
        whole = round(time.monotonic() - started, 1)
        # The model's own figure leaves out waiting for the GPU and loading the model.
        own = ctx.background.generation_seconds
        seconds = whole if own is None else own
        times = [(PROCESSING_TIME, f"{seconds:.1f} s")]
        if whole - seconds >= 1.0:
            times.append(("With waiting and loading", f"{whole:.1f} s"))
        ctx.show(StageKey.PROPAGATE, [*given, *times])
        if self._previews is not None:
            # A real file: the viewer then shows this job's own result, not a stand-in.
            await ctx.report(0.99, "Making the result ready to view")
            await self._previews.show(clip, job.id, ctx.background, ctx.fps)
        await ctx.report(
            1.0,
            f"{PROPAGATION_MODEL_NAME} returned {ctx.background.frame_count} frames "
            f"in {seconds:.1f} s",
        )


class QcStage:
    """Blocks delivery unless the model's output lines up with the original shot."""

    key = StageKey.QC

    async def run(self, ctx: StageContext) -> None:
        background = ctx.require(ctx.background, "model output")
        checks = qc.run_delivery_checks(ctx.clip, background, ctx.fps)
        ctx.job.qc_checks = checks

        if not qc.all_passed(checks):
            raise StageFailure(f"Delivery checks failed. {qc.describe_failures(checks)}")
        await ctx.report(1.0, f"All {len(checks)} delivery checks passed")


class ScoreStage:
    """Records how close the composite is to a manual comp. It never blocks delivery."""

    key = StageKey.SCORE

    def __init__(self, scorer: QualityScorer) -> None:
        self._scorer = scorer

    async def run(self, ctx: StageContext) -> None:
        output = ctx.require(ctx.job.output, "final composite")
        ctx.job.quality = await self._scorer.score(
            ctx.clip, output, ctx.job.options.keyframe_source, ctx.job.options.fault
        )
        quality = ctx.job.quality
        await ctx.report(1.0, f"{quality.metric}: {quality.value:.3f} (lower is closer)")
