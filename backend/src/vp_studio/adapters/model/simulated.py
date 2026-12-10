"""PLACEHOLDER for keyframe propagation (the video model, LTX Ripple) and foreground relight.

The real propagation step: give the model the keyframe and the original background video,
get back the background video with the keyframe's look. This placeholder calls no model.
It counts through the frames, then hands back the path-traced video that is already in the
shot folder, which is what the model is trained to produce. For a shot with real footage
and no such video it stops, instead of inventing a result.

TO CONNECT THE MODEL: replace the body of ``_run_model`` with the call to LTX Ripple. Its
inputs are ``request.keyframe.path`` and ``request.background_video``, and it must return
the path of the video it wrote. Nothing else in the application changes.
"""

import asyncio

from vp_studio.adapters.model.output import measured_output, output_as_asked
from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import FaultInjection, StageKey
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import OutputSpec
from vp_studio.domain.pipeline import STAGE_BY_KEY
from vp_studio.ports.model_client import (
    PROPAGATION_MODEL_NAME,
    ForegroundRelightRequest,
    PropagationRequest,
)
from vp_studio.ports.progress import ProgressCallback

_SECONDS_PER_FRAME = 0.12  # demo pace for a shot whose output is a real file


class SimulatedModelClient:
    name = f"Placeholder for {PROPAGATION_MODEL_NAME}"

    def __init__(self, clock: SimulationClock) -> None:
        self._clock = clock

    async def propagate(
        self, request: PropagationRequest, on_progress: ProgressCallback
    ) -> OutputSpec:
        path = await self._run_model(request, on_progress)
        # The returned file is measured, so the delivery checks judge the real video.
        output = measured_output(path, request) or output_as_asked(path, request)
        if request.debug_fault is FaultInjection.SHORT_OUTPUT:
            # The kind of off-by-one that QC exists to catch.
            output = output.model_copy(update={"frame_count": output.frame_count - 1})
        if request.debug_fault is FaultInjection.WRONG_FORMAT:
            # A web-style file: fine to look at, but it would not grade like the plate.
            output = output.model_copy(
                update={"colourspace": "sRGB", "codec": "H.264", "bit_depth": 8}
            )
        return output

    async def _run_model(self, request: PropagationRequest, on_progress: ProgressCallback) -> str:
        """REPLACE THIS BODY with the LTX Ripple call. Returns the new background video's path."""
        total_seconds = STAGE_BY_KEY[StageKey.PROPAGATE].simulated_seconds
        reference = request.reference_output
        if reference is None and request.needs_real_output:
            # Real footage, and no finished background on disk: there is nothing true to
            # hand back, so stop here instead of inventing a result.
            raise ModelError(
                "The model has not returned a background for this shot yet. Every step "
                "before this one is done. Send the shot again once the model is connected."
            )
        if reference is not None:
            # A shot with a real file to hand back runs longer, one report per frame, so
            # the frames can be watched as they arrive.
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
        return reference or request.output_path

    async def relight_foreground(
        self, request: ForegroundRelightRequest, on_progress: ProgressCallback
    ) -> str:
        await self._clock.work(
            StageKey.RELIGHT_FOREGROUND,
            on_progress,
            "Relighting the foreground to match the new background",
        )
        return request.output_path


def _scaled(callback: ProgressCallback, ceiling: float) -> ProgressCallback:
    """Wrap ``callback`` so a full run only reaches ``ceiling`` instead of 1.0."""

    async def wrapper(fraction: float, message: str) -> None:
        await callback(fraction * ceiling, message)

    return wrapper
