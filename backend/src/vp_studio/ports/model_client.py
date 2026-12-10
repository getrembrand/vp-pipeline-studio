"""Ports for the two Rembrand models. THESE ARE THE INTEGRATION POINTS FOR THE MODELS.

Two models, two ports, so each can be connected on the day it is ready:

``KeyframeModelClient``   TraceLift, run on Qwen Image Edit. It is given one frame of the
                          original background and returns that frame as an image with a
                          path-traced look. No path tracer runs.
``RelightModelClient``    The video model, LTX Ripple. It is given that keyframe and the original
                          background video and returns the background video with the
                          keyframe's look on every frame. It can also relight the foreground.

"The original background" is the background the user provides for the shot: the Lumen
render of the Unreal take.

The rest of the application only knows these interfaces. Until the models are connected,
the placeholders in ``adapters/model/simulated_keyframe.py`` and
``adapters/model/simulated.py`` answer instead. To connect a model, replace the body of the
placeholder's method with the model call, or switch to the HTTP adapters in
``adapters/model/tracelift_http.py`` and ``adapters/model/rembrand_http.py``.
"""

from typing import Protocol

from pydantic import BaseModel

from vp_studio.domain.enums import FaultInjection, LightingMode, TimeOfDay
from vp_studio.domain.models import Keyframe, OutputSpec, Resolution
from vp_studio.ports.progress import ProgressCallback

# The keyframe step, as people see it in the app, and the model that runs it.
KEYFRAME_MODEL_NAME = "TraceLift"
KEYFRAME_MODEL_ENGINE = "Qwen Image Edit"
# The model that carries the keyframe over the whole background video.
PROPAGATION_MODEL_NAME = "LTX Ripple"

# The fields of each request that go to the model. Everything else stays in this app.
KEYFRAME_MODEL_FIELDS = {
    "job_id", "shot", "set_name", "background_image", "background_video", "frame_index",
    "output_path",
}  # fmt: skip
PROPAGATION_MODEL_FIELDS = {
    "job_id", "shot", "keyframe", "background_video", "output_path",
    # How to deliver the new video, so it can sit above the shot: the picture size, and
    # whether the file is tagged with a colourspace.
    "resolution", "colourspace",
}  # fmt: skip


class Look(BaseModel):
    """The lighting the producer asked for in the panel. Used by the foreground relight."""

    lighting: LightingMode = LightingMode.KEEP
    time_of_day: TimeOfDay | None = None


class KeyframeRequest(BaseModel):
    """Keyframe generation: one frame of the original background in, one image out."""

    job_id: str
    shot: str
    # The shot's set (its Lumen map). TraceLift has one LoRA per scene and picks it by this.
    set_name: str = ""
    # THE MODEL INPUT: the original background at the keyframe's frame. As a still when
    # the shot folder holds one; otherwise take frame ``frame_index`` of the video.
    background_image: str | None = None
    background_video: str
    frame_index: int  # which frame of the shot the keyframe shows, counted from 0
    output_path: str  # where the keyframe image should be written
    # Placeholder only: the path-traced still of the same frame from the shot folder, handed
    # back as the model's output. The model never sees it.
    reference_output: str | None = None
    # Placeholder only: the shot has real footage, so only a real still can be its keyframe.
    needs_real_output: bool = False

    @property
    def model_inputs(self) -> dict[str, object]:
        """Exactly what goes to the model."""
        return self.model_dump(mode="json", include=KEYFRAME_MODEL_FIELDS)


class PropagationRequest(BaseModel):
    """Keyframe propagation: the keyframe and the original background video in, video out."""

    job_id: str
    shot: str
    # THE MODEL INPUTS: the keyframe image and the original background video.
    keyframe: Keyframe
    background_video: str
    output_path: str  # where the new background video should be written
    # What the output must match for delivery. The size and the colourspace are sent to the
    # model; all of it describes the output when the returned file cannot be measured.
    start_frame: int
    frame_count: int
    fps: int
    resolution: Resolution
    colourspace: str
    codec: str
    bit_depth: int
    # Placeholder only: the path-traced video from the shot folder, handed back as the
    # model's output, and the plate's own start timecode to compare its timecode with.
    reference_output: str | None = None
    # Placeholder only: the shot has real footage, so only a real file can be its output.
    needs_real_output: bool = False
    source_timecode: str | None = None
    # Test hook. Never sent.
    debug_fault: FaultInjection = FaultInjection.NONE

    @property
    def model_inputs(self) -> dict[str, object]:
        """Exactly what goes to the model."""
        return self.model_dump(mode="json", include=PROPAGATION_MODEL_FIELDS)


class ForegroundRelightRequest(BaseModel):
    """Ask for the filmed foreground to be relit to match the new background."""

    job_id: str
    raw_plate: str
    matte: str
    background: str  # the new background the foreground has to match
    look: Look
    output_path: str


class KeyframeModelClient(Protocol):
    """TraceLift: one frame of the original background in, a path-traced look out."""

    name: str

    async def generate_keyframe(
        self, request: KeyframeRequest, on_progress: ProgressCallback
    ) -> Keyframe:
        """Return the generated keyframe. Raises ``ModelError`` on failure."""
        ...


class RelightModelClient(Protocol):
    name: str

    async def propagate(
        self, request: PropagationRequest, on_progress: ProgressCallback
    ) -> OutputSpec:
        """Return the new background video, described. Raises ``ModelError``."""
        ...

    async def relight_foreground(
        self, request: ForegroundRelightRequest, on_progress: ProgressCallback
    ) -> str:
        """Return the path of the relit foreground plate. Raises ``ModelError``."""
        ...
