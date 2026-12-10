"""The placeholder for the video model never invents a result for real footage."""

import pytest

from vp_studio.adapters.model.simulated import SimulatedModelClient
from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import KeyframeSource
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import Keyframe, Resolution
from vp_studio.ports.model_client import PropagationRequest

pytestmark = pytest.mark.anyio


def request(needs_real_output: bool) -> PropagationRequest:
    return PropagationRequest(
        job_id="job_1",
        shot="A_CAM1_t4",
        background_video="/shots/A_CAM1_t4/lumen/A_CAM1_t4_lumen.mov",
        keyframe=Keyframe(path="key.png", frame_index=62, source=KeyframeSource.PATH_TRACED),
        start_frame=90000,
        frame_count=125,
        fps=25,
        resolution=Resolution(width=1920, height=1080),
        colourspace="Rec.709",
        codec="Apple ProRes 422 HQ",
        bit_depth=10,
        output_path="/out/bg.mov",
        needs_real_output=needs_real_output,
    )


async def ignore(_fraction: float, _message: str) -> None:
    return None


async def test_real_footage_without_a_finished_background_stops_at_the_model() -> None:
    model = SimulatedModelClient(SimulationClock(speed=0))
    with pytest.raises(ModelError, match="has not returned a background"):
        await model.propagate(request(needs_real_output=True), ignore)


async def test_an_illustrated_shot_still_gets_a_described_output() -> None:
    model = SimulatedModelClient(SimulationClock(speed=0))
    output = await model.propagate(request(needs_real_output=False), ignore)
    assert (output.path, output.frame_count) == ("/out/bg.mov", 125)
