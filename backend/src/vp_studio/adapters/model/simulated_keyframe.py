"""PLACEHOLDER for keyframe generation (TraceLift, run on Qwen Image Edit).

The real step: give the model one frame of the original background, get back one image.
This placeholder calls no model. It waits a few seconds, then hands back the path-traced
keyframe that is already in the shot folder, which is the picture the model is trained to
produce for that frame. For a shot with real footage and no such still it stops, instead of
inventing a keyframe.

TO CONNECT THE MODEL: replace the body of ``_run_model`` with the call to Qwen Image Edit.
Its input is ``request.background_image`` (or frame ``request.frame_index`` of
``request.background_video`` when there is no still), and it must return the path of the
image it wrote. Nothing else in the application changes.
"""

from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import KeyframeSource
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import Keyframe
from vp_studio.ports.model_client import (
    KEYFRAME_MODEL_ENGINE,
    KEYFRAME_MODEL_NAME,
    KeyframeRequest,
)
from vp_studio.ports.progress import ProgressCallback

_SECONDS = 5.0  # demo pace for one keyframe
_STEPS = 28  # the steps the placeholder counts through


class SimulatedTraceLift:
    name = f"Placeholder for {KEYFRAME_MODEL_NAME} ({KEYFRAME_MODEL_ENGINE})"

    def __init__(self, clock: SimulationClock) -> None:
        self._clock = clock

    async def generate_keyframe(
        self, request: KeyframeRequest, on_progress: ProgressCallback
    ) -> Keyframe:
        path = await self._run_model(request, on_progress)
        return Keyframe(
            path=path, frame_index=request.frame_index, source=KeyframeSource.IMAGE_LORA
        )

    async def _run_model(self, request: KeyframeRequest, on_progress: ProgressCallback) -> str:
        """REPLACE THIS BODY with the Qwen Image Edit call. Returns the keyframe's path."""
        frame = f"frame {request.frame_index}"
        await on_progress(
            0.05, f"{KEYFRAME_MODEL_NAME} is reading {frame} of the original background"
        )
        if request.reference_output is None and request.needs_real_output:
            raise ModelError(
                f"{KEYFRAME_MODEL_NAME} has not returned a keyframe for this shot yet. Every "
                "step before this one is done. Send the shot again once the model is "
                "connected, or import a path-traced still."
            )

        async def report(fraction: float, _message: str) -> None:
            step = max(1, round(fraction * _STEPS))
            await on_progress(
                0.05 + 0.95 * fraction,
                f"{KEYFRAME_MODEL_NAME} is editing {frame}: step {step} of {_STEPS}",
            )

        await self._clock.work_in_steps(_SECONDS, _STEPS, report, "")
        return request.reference_output or request.output_path
