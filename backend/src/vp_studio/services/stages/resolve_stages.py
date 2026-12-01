"""Stages that talk to DaVinci Resolve: the start and the end of the round trip."""

from vp_studio.domain.enums import StageKey
from vp_studio.domain.timecode import frames_to_timecode
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.stages.base import StageContext, name


class IngestStage:
    key = StageKey.INGEST

    def __init__(self, resolve: ResolveGateway) -> None:
        self._resolve = resolve

    async def run(self, ctx: StageContext) -> None:
        clip = await self._resolve.get_clip(ctx.clip.id)
        start = frames_to_timecode(clip.start_frame, ctx.fps)
        end = frames_to_timecode(clip.end_frame, ctx.fps)
        ctx.show(StageKey.INGEST, [
            ("Shot", clip.name),
            ("Range", f"{start} to {end}, {clip.frame_count} frames"),
            ("Format", f"{clip.resolution}, {clip.codec}, {clip.bit_depth}-bit"),
        ])  # fmt: skip
        await ctx.report(
            1.0, f"{clip.name}: {start} to {end}, {clip.frame_count} frames, {clip.resolution}"
        )


class LocateLayersStage:
    key = StageKey.LOCATE_LAYERS

    def __init__(self, resolve: ResolveGateway) -> None:
        self._resolve = resolve

    async def run(self, ctx: StageContext) -> None:
        ctx.layers = layers = await self._resolve.locate_layers(ctx.clip)
        ctx.show(StageKey.LOCATE_LAYERS, [
            ("Plate", name(layers.raw_plate)),
            ("Matte", name(layers.matte)),
            ("Camera track", name(layers.camera_track)),
            ("Unreal take", layers.unreal_take),
        ])  # fmt: skip
        await ctx.report(1.0, f"Found plate, matte, camera track and take {ctx.layers.unreal_take}")


class DeliverStage:
    key = StageKey.DELIVER

    def __init__(self, resolve: ResolveGateway) -> None:
        self._resolve = resolve

    async def run(self, ctx: StageContext) -> None:
        output = ctx.require(ctx.job.output, "final composite")
        result = await self._resolve.place_result(ctx.clip, output, ctx.job.id, ctx.job.version)
        timecode = frames_to_timecode(result.start_frame, ctx.fps)
        ctx.show(StageKey.DELIVER, [
            ("Placed", f"AI v{result.version:02d} on V2 at {timecode}"),
            ("Length", f"{result.frame_count} frames, same as the original"),
        ])  # fmt: skip
        await ctx.report(1.0, f"Placed v{result.version:02d} on V2 at {timecode}")
