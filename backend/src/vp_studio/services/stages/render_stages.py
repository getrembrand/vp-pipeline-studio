"""Stages that render or composite: Lumen and G-buffers, the keyframe, the final comp."""

import time

from vp_studio.domain.enums import KeyframeSource, StageKey
from vp_studio.domain.errors import StageSkipped
from vp_studio.domain.models import Keyframe
from vp_studio.ports.model_client import (
    KEYFRAME_MODEL_ENGINE,
    KEYFRAME_MODEL_NAME,
    ForegroundRelightRequest,
    KeyframeModelClient,
    KeyframeRequest,
    Look,
    RelightModelClient,
)
from vp_studio.ports.render_gateway import RenderGateway
from vp_studio.services.stages.base import StageContext, look_text, name

_OUTPUT_ROOT = "/mnt/nas/pipeline/out"
# The label of the measured time the keyframe model took, among the stage's details.
GENERATION_TIME = "Generation time"


class RenderLumenStage:
    key = StageKey.RENDER_LUMEN

    def __init__(self, render: RenderGateway) -> None:
        self._render = render

    async def run(self, ctx: StageContext) -> None:
        layers = ctx.require(ctx.layers, "layers")
        ctx.renders = renders = await self._render.render_realtime(ctx.clip, layers, ctx.report)
        ctx.show(StageKey.RENDER_LUMEN, [
            ("Lumen video", name(renders.lumen)),
            ("Depth video", name(renders.depth)),
            ("Normals video", name(renders.normals)),
            ("Frames", str(renders.frame_count)),
        ])  # fmt: skip
        await ctx.report(1.0, f"Lumen, depth and normals ready ({ctx.renders.frame_count} frames)")


class KeyframeStage:
    """Produces the one reference frame: TraceLift makes it from the Lumen render, or the
    user's own path-traced still is used."""

    key = StageKey.KEYFRAME

    def __init__(self, render: RenderGateway, model: KeyframeModelClient) -> None:
        self._render = render
        self._model = model

    async def run(self, ctx: StageContext) -> None:
        layers = ctx.require(ctx.layers, "layers")
        renders = ctx.require(ctx.renders, "Lumen render")

        clip = ctx.clip
        if ctx.job.options.keyframe_source is KeyframeSource.PATH_TRACED and clip.keyframe_path:
            # The user gave a path-traced frame, so nothing is rendered here.
            ctx.keyframe = Keyframe(
                path=clip.keyframe_path,
                frame_index=clip.keyframe_frame,
                source=KeyframeSource.PATH_TRACED,
            )
            ctx.show(StageKey.KEYFRAME, [
                ("Keyframe", name(clip.keyframe_path)),
                ("Frame", f"{clip.keyframe_frame} (0 to {clip.frame_count - 1})"),
                ("Made by", "Path tracer, imported by the user"),
            ])  # fmt: skip
            await ctx.report(
                1.0,
                f"Using the imported path-traced keyframe "
                f"(frame {clip.keyframe_frame}, 0 to {clip.frame_count - 1})",
            )
        elif ctx.job.options.keyframe_source is KeyframeSource.PATH_TRACED:
            ctx.keyframe = await self._render.path_trace_keyframe(ctx.clip, layers, ctx.report)
            await ctx.report(1.0, "Keyframe path traced (frame 0)")
        else:
            await self._generate(ctx, renders.lumen)

    async def _generate(self, ctx: StageContext, background_video: str) -> None:
        """Have TraceLift make the keyframe from one frame of the Lumen render."""
        clip, job = ctx.clip, ctx.job
        frame_index = clip.generation_frame
        frame = f"frame {frame_index} (0 to {clip.frame_count - 1})"
        # The folder's stills show the frame the folder names. For any other frame the model
        # is given that frame of the video instead.
        same_frame = frame_index == clip.keyframe_frame
        still = clip.background_frame_path if same_frame else None
        request = KeyframeRequest(
            job_id=job.id,
            shot=clip.name,
            set_name=clip.set_name,
            background_image=still,
            background_video=background_video,
            frame_index=frame_index,
            output_path=f"{_OUTPUT_ROOT}/{clip.name}_v{job.version:02d}_keyframe.exr",
            reference_output=clip.keyframe_path if same_frame else None,
            needs_real_output=clip.real_footage and not (clip.keyframe_path and same_frame),
        )
        source = still or background_video
        given = [
            ("Given", f"Original background: {name(source)}, {frame}"),
            ("Made by", f"{KEYFRAME_MODEL_NAME} ({KEYFRAME_MODEL_ENGINE}), no path tracing"),
        ]
        ctx.show(StageKey.KEYFRAME, given)
        started = time.monotonic()
        keyframe = await self._model.generate_keyframe(request, ctx.report)
        whole = round(time.monotonic() - started, 1)
        # The model's own figure leaves out waiting for its turn and loading the model.
        seconds = whole if keyframe.generation_seconds is None else keyframe.generation_seconds
        ctx.keyframe = keyframe.model_copy(update={"generation_seconds": seconds})
        times = [(GENERATION_TIME, f"{seconds:.1f} s")]
        if whole - seconds >= 1.0:
            times.append(("With waiting and loading", f"{whole:.1f} s"))
        ctx.show(StageKey.KEYFRAME, [("Keyframe", name(keyframe.path)), *given, *times])
        await ctx.report(
            1.0,
            f"Keyframe generated by {KEYFRAME_MODEL_NAME} in {seconds:.1f} s, "
            f"no path tracing: {frame}",
        )


class RelightForegroundStage:
    """Optional: an AI model relights the filmed foreground to match the new background.

    It runs only when the user switched it on for the shot. The relit plate replaces the
    original one for the recomposite that follows; the original file is not changed.
    """

    key = StageKey.RELIGHT_FOREGROUND

    def __init__(self, model: RelightModelClient) -> None:
        self._model = model

    async def run(self, ctx: StageContext) -> None:
        layers = ctx.require(ctx.layers, "layers")
        background = ctx.require(ctx.background, "model output")
        options = ctx.job.options
        if not options.relight_foreground:
            raise StageSkipped("Not switched on for this shot. The foreground is used as filmed.")

        request = ForegroundRelightRequest(
            job_id=ctx.job.id,
            raw_plate=layers.raw_plate,
            matte=layers.matte,
            background=background.path,
            look=Look(lighting=options.lighting, time_of_day=options.time_of_day),
            output_path=f"{_OUTPUT_ROOT}/{ctx.clip.name}_v{ctx.job.version:02d}_fg_relit.mov",
        )
        relit_plate = await self._model.relight_foreground(request, ctx.report)
        ctx.show(StageKey.RELIGHT_FOREGROUND, [
            ("Given", f"{name(layers.raw_plate)}, {name(layers.matte)}"),
            ("Matched to", name(background.path)),
            ("Look", look_text(options)),
            ("Made", name(relit_plate)),
        ])  # fmt: skip
        ctx.layers = layers.model_copy(update={"raw_plate": relit_plate})
        ctx.foreground_relit = True
        await ctx.report(1.0, "Foreground relit to match the new background")


class RecompositeStage:
    key = StageKey.RECOMPOSITE

    def __init__(self, render: RenderGateway) -> None:
        self._render = render

    async def run(self, ctx: StageContext) -> None:
        layers = ctx.require(ctx.layers, "layers")
        background = ctx.require(ctx.background, "model output")
        ctx.show(StageKey.RECOMPOSITE, [
            ("Foreground", "Relit" if ctx.foreground_relit else "As filmed"),
            ("Matte", name(layers.matte)),
            ("Background", name(background.path)),
        ])  # fmt: skip
        ctx.job.output = await self._render.recomposite(ctx.clip, layers, background, ctx.report)
        foreground = "Relit foreground" if ctx.foreground_relit else "Foreground"
        await ctx.report(1.0, f"{foreground} composited over the new background")
