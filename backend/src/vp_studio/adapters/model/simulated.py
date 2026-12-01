"""Stand-in for the Rembrand model. Produces no pixels, only a plausible answer."""

import asyncio
from pathlib import Path

from vp_studio.adapters.package.probe import probe
from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import FaultInjection, KeyframeSource, StageKey
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import Keyframe, OutputSpec, Resolution
from vp_studio.domain.pipeline import STAGE_BY_KEY
from vp_studio.domain.timecode import timecode_to_frames
from vp_studio.ports.model_client import (
    ForegroundRelightRequest,
    KeyframeRequest,
    PropagationRequest,
)
from vp_studio.ports.progress import ProgressCallback

_SECONDS_PER_FRAME = 0.12  # demo pace for a shot whose output is a real file


class SimulatedModelClient:
    name = "Simulated model"

    def __init__(self, clock: SimulationClock) -> None:
        self._clock = clock

    async def generate_keyframe(self, request: KeyframeRequest) -> Keyframe:
        return Keyframe(
            path=request.lumen.replace("lumen", "keyframe_lora").replace(".mov", ".exr"),
            frame_index=request.frame_index,
            source=KeyframeSource.IMAGE_LORA,
        )

    async def propagate(
        self, request: PropagationRequest, on_progress: ProgressCallback
    ) -> OutputSpec:
        total_seconds = STAGE_BY_KEY[StageKey.PROPAGATE].simulated_seconds
        # A shot with a real file to hand back runs longer, one report per frame, so the
        # frames can be watched as they arrive.
        reference = _reference(request)
        if reference is not None:
            total_seconds = max(total_seconds, request.frame_count * _SECONDS_PER_FRAME)

        async def report_frames(fraction: float, _message: str) -> None:
            done = round(fraction * request.frame_count)
            await on_progress(fraction, f"Frame {done} of {request.frame_count}")

        async def work(share: float) -> None:
            steps = round(request.frame_count * share)
            await self._clock.work_in_steps(
                total_seconds * share, steps, _scaled(report_frames, share), ""
            )

        if request.debug_fault is FaultInjection.MODEL_TIMEOUT:
            await work(0.4)
            raise ModelError("Model API timed out after 3 attempts (simulated fault).")

        if request.debug_fault is FaultInjection.STALL:
            await work(0.3)
            await asyncio.Event().wait()  # hangs until the job is cancelled

        await work(1.0)

        output = reference or OutputSpec(
            path=request.output_path,
            start_frame=request.start_frame,
            frame_count=request.frame_count,
            fps=request.fps,
            resolution=request.resolution,
            colourspace=request.colourspace,
            codec=request.codec,
            bit_depth=request.bit_depth,
        )
        if request.debug_fault is FaultInjection.SHORT_OUTPUT:
            # The kind of off-by-one that QC exists to catch.
            output = output.model_copy(update={"frame_count": output.frame_count - 1})
        if request.debug_fault is FaultInjection.WRONG_FORMAT:
            # A web-style file: fine to look at, but it would not grade like the plate.
            output = output.model_copy(
                update={"colourspace": "sRGB", "codec": "H.264", "bit_depth": 8}
            )
        return output

    async def relight_foreground(
        self, request: ForegroundRelightRequest, on_progress: ProgressCallback
    ) -> str:
        await self._clock.work(
            StageKey.RELIGHT_FOREGROUND,
            on_progress,
            "Relighting the foreground to match the new background",
        )
        return request.output_path


def _reference(request: PropagationRequest) -> OutputSpec | None:
    """Describe the real file a shot folder gave as the model's output, read from disk.

    What is measured: frame count, resolution, codec, bit depth, colour tags and start
    timecode. None when there is no such file or it cannot be read.
    """
    if not request.reference_output:
        return None
    info = probe(Path(request.reference_output))
    if info is None:
        return None
    offset = 0
    if info.timecode and request.source_timecode:
        offset = timecode_to_frames(info.timecode, request.fps) - timecode_to_frames(
            request.source_timecode, request.fps
        )
    return OutputSpec(
        path=request.reference_output,
        start_frame=request.start_frame + offset,
        frame_count=info.frame_count or request.frame_count,
        fps=request.fps,
        resolution=Resolution(width=info.width, height=info.height),
        colourspace=info.colourspace,
        codec=info.codec,
        bit_depth=info.bit_depth or request.bit_depth,
    )


def _scaled(callback: ProgressCallback, ceiling: float) -> ProgressCallback:
    """Wrap ``callback`` so a full run only reaches ``ceiling`` instead of 1.0."""

    async def wrapper(fraction: float, message: str) -> None:
        await callback(fraction * ceiling, message)

    return wrapper
