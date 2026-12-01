"""The Resolve scripting adapter, driven by a fake of Resolve's API objects."""

import pytest

from tests.fake_resolve import FakeResolve
from vp_studio.adapters.resolve.scripting import ResolveScriptingGateway
from vp_studio.domain.enums import ClipStatus
from vp_studio.domain.errors import StageFailure
from vp_studio.domain.models import OutputSpec

pytestmark = pytest.mark.anyio

SHOT_PROPERTIES = {
    "Resolution": "1920x1080",
    "Video Codec": "Apple ProRes 422 HQ",
    "Bit Depth": "10",
    "Take": "Bekasi/B001_0014",
}


def make_gateway(end_frame_inclusive: bool = True) -> tuple[ResolveScriptingGateway, FakeResolve]:
    resolve = FakeResolve(end_frame_inclusive)
    resolve.add_shot("B_B001_0014.mov", 90125, 125, **SHOT_PROPERTIES)
    return ResolveScriptingGateway(resolve), resolve


async def test_timeline_is_read_from_video_track_one() -> None:
    gateway, _ = make_gateway()
    timeline = await gateway.get_timeline()
    (clip,) = timeline.clips

    assert timeline.fps == 25
    assert (clip.name, clip.start_frame, clip.frame_count) == ("B_B001_0014", 90125, 125)
    assert (str(clip.resolution), clip.codec, clip.bit_depth) == (
        "1920x1080",
        "Apple ProRes 422 HQ",
        10,
    )
    assert clip.colourspace == "Rec.709 Gamma 2.4"  # falls back to the timeline setting
    assert clip.status is ClipStatus.UNTOUCHED


async def test_a_clip_coloured_orange_in_resolve_is_marked() -> None:
    gateway, resolve = make_gateway()
    resolve.timeline.tracks[0][0].SetClipColor("Orange")
    (clip,) = (await gateway.get_timeline()).clips
    assert clip.status is ClipStatus.MARKED


async def test_status_is_written_as_a_clip_colour() -> None:
    gateway, resolve = make_gateway()
    item = resolve.timeline.tracks[0][0]
    clip = await gateway.set_clip_status(item.GetUniqueId(), ClipStatus.REJECTED, "Too bright")
    assert item.GetClipColor() == "Pink"
    assert (clip.status, clip.note) == (ClipStatus.REJECTED, "Too bright")

    await gateway.set_clip_status(item.GetUniqueId(), ClipStatus.UNTOUCHED)
    assert item.GetClipColor() == ""


@pytest.mark.parametrize("end_frame_inclusive", [True, False])
async def test_result_lands_on_v2_at_the_original_frame(end_frame_inclusive: bool) -> None:
    gateway, resolve = make_gateway(end_frame_inclusive)
    (clip,) = (await gateway.get_timeline()).clips
    output = OutputSpec(
        path="/out/B_B001_0014_v01_comp.mov",
        start_frame=clip.start_frame,
        frame_count=clip.frame_count,
        fps=25,
        resolution=clip.resolution,
        colourspace=clip.colourspace,
        codec=clip.codec,
        bit_depth=clip.bit_depth,
    )

    result = await gateway.place_result(clip, output, "job_1", 1)
    assert (result.start_frame, result.frame_count) == (90125, 125)
    assert len(resolve.timeline.tracks[1]) == 1
    assert (await gateway.get_timeline()).results == [result]

    await gateway.place_result(clip, output, "job_2", 2)  # replaces v01
    assert len(resolve.timeline.tracks[1]) == 1

    await gateway.remove_result(clip.id)
    assert resolve.timeline.tracks[1] == []
    assert (await gateway.get_timeline()).results == []


async def test_missing_layer_files_stop_the_job_with_their_names() -> None:
    gateway, _ = make_gateway()
    (clip,) = (await gateway.get_timeline()).clips
    with pytest.raises(StageFailure, match="B_B001_0014_matte.mov"):
        await gateway.locate_layers(clip)
