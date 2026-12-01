"""Port for the relight model. THIS IS THE INTEGRATION POINT FOR THE REMBRAND API.

The rest of the application only knows this interface. To connect the real model,
implement it in ``adapters/model/rembrand_http.py``; nothing else has to change.
"""

from typing import Protocol

from pydantic import BaseModel

from vp_studio.domain.enums import FaultInjection, LightingMode, TimeOfDay
from vp_studio.domain.models import Keyframe, OutputSpec, Resolution
from vp_studio.ports.progress import ProgressCallback


class KeyframeRequest(BaseModel):
    """Ask the image model to predict the physically correct look of one Lumen frame."""

    lumen: str
    frame_index: int


class Look(BaseModel):
    """The lighting the producer asked for in the panel."""

    lighting: LightingMode = LightingMode.KEEP
    time_of_day: TimeOfDay | None = None


class PropagationRequest(BaseModel):
    """Everything the video model needs to restyle one shot."""

    job_id: str
    lumen: str
    depth: str
    normals: str
    keyframe: Keyframe
    start_frame: int
    frame_count: int
    fps: int
    resolution: Resolution
    colourspace: str
    codec: str
    bit_depth: int
    output_path: str
    # Simulation only: a finished file to hand back as the output, and the plate's own
    # start timecode to compare its timecode with. Real adapters must ignore both.
    reference_output: str | None = None
    source_timecode: str | None = None
    look: Look = Look()
    # Test hook. Real adapters must ignore it.
    debug_fault: FaultInjection = FaultInjection.NONE


class ForegroundRelightRequest(BaseModel):
    """Ask for the filmed foreground to be relit to match the new background."""

    job_id: str
    raw_plate: str
    matte: str
    background: str  # the new background the foreground has to match
    look: Look
    output_path: str


class RelightModelClient(Protocol):
    name: str

    async def generate_keyframe(self, request: KeyframeRequest) -> Keyframe:
        """Return a keyframe without path tracing. Raises ``ModelError`` on failure."""
        ...

    async def propagate(
        self, request: PropagationRequest, on_progress: ProgressCallback
    ) -> OutputSpec:
        """Restyle every frame and describe the produced clip. Raises ``ModelError``."""
        ...

    async def relight_foreground(
        self, request: ForegroundRelightRequest, on_progress: ProgressCallback
    ) -> str:
        """Return the path of the relit foreground plate. Raises ``ModelError``."""
        ...
