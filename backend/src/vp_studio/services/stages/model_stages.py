"""The stages that call the relight model, and the checks on what it returns."""

from vp_studio.domain.enums import StageKey
from vp_studio.domain.errors import StageFailure
from vp_studio.ports.model_client import (
    Look,
    PropagationRequest,
    RelightModelClient,
)
from vp_studio.ports.quality_scorer import QualityScorer
from vp_studio.services import qc
from vp_studio.services.stages.base import StageContext, look_text, name

_OUTPUT_ROOT = "/mnt/nas/pipeline/out"


class PropagateStage:
    key = StageKey.PROPAGATE

    def __init__(self, model: RelightModelClient) -> None:
        self._model = model

    async def run(self, ctx: StageContext) -> None:
        renders = ctx.require(ctx.renders, "Lumen render")
        keyframe = ctx.require(ctx.keyframe, "keyframe")
        clip, job = ctx.clip, ctx.job

        request = PropagationRequest(
            job_id=job.id,
            lumen=renders.lumen,
            depth=renders.depth,
            normals=renders.normals,
            keyframe=keyframe,
            start_frame=clip.start_frame,
            frame_count=clip.frame_count,
            fps=ctx.fps,
            resolution=clip.resolution,
            colourspace=clip.colourspace,
            codec=clip.codec,
            bit_depth=clip.bit_depth,
            output_path=f"{_OUTPUT_ROOT}/{clip.name}_v{job.version:02d}_bg.mov",
            reference_output=clip.model_output_path,
            source_timecode=clip.source_timecode,
            look=Look(lighting=job.options.lighting, time_of_day=job.options.time_of_day),
            debug_fault=job.options.fault,
        )
        ctx.show(StageKey.PROPAGATE, [
            ("Lumen video", name(renders.lumen)),
            ("Depth and normals", f"{name(renders.depth)}, {name(renders.normals)}"),
            ("Keyframe", f"{name(keyframe.path)}, frame {keyframe.frame_index + 1}"),
            ("Look", look_text(job.options)),
            ("Deliver as", f"{clip.resolution}, {clip.codec}, {clip.bit_depth}-bit, {ctx.fps} fps"),
        ])  # fmt: skip
        ctx.background = await self._model.propagate(request, ctx.report)
        await ctx.report(1.0, f"Model returned {ctx.background.frame_count} frames")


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
