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


# ------------------------------------------------- Whisper's stage naming (COMP on V1)

STAGE_COMP = "/nas/e2e/CAM A/COMP/BEKASI_AI_CAM1-COMP-A001_0004.mov"


def make_stage_gateway(plate: str | None) -> tuple[ResolveScriptingGateway, list[tuple]]:
    """A timeline whose V1 clip is a stage comp, 2 frames into its file."""
    resolve = FakeResolve()
    item = resolve.add_shot(
        "BEKASI_AI_CAM1-COMP-A001_0004.mov",
        90000,
        125,
        **{**SHOT_PROPERTIES, "File Path": STAGE_COMP, "Start TC": "13:18:01:19"},
    )
    item.GetSourceStartFrame = lambda: 2  # type: ignore[attr-defined]
    asked: list[tuple] = []

    def find_plate(folder: str, first_frame: int, frame_count: int, fps: int) -> str | None:
        asked.append((folder, first_frame, frame_count, fps))
        return plate

    return ResolveScriptingGateway(resolve, find_plate), asked


async def test_a_stage_comp_on_v1_is_resolved_to_its_layers() -> None:
    raw = "/nas/e2e/CAM A/RAW/A001_12011318_C063.mov"
    gateway, asked = make_stage_gateway(raw)
    (clip,) = (await gateway.get_timeline()).clips

    assert clip.source_path == raw  # the plate is the camera original, not the comp
    assert clip.matte == "/nas/e2e/CAM A/MATTE/BEKASI_AI_CAM1-MATTE-A001_0004.mov"
    assert clip.lumen_path == "/nas/e2e/CAM A/BG/BEKASI_AI_CAM1-BG-A001_0004.mov"
    assert clip.source_timecode == "13:18:01:21"  # file start plus the 2 frame offset
    # The camera original is looked for in the RAW folder, by the cut's timecode.
    assert asked == [("/nas/e2e/CAM A/RAW", (13 * 3600 + 18 * 60 + 1) * 25 + 21, 125, 25)]


async def test_a_stage_comp_without_a_camera_original_fails_clearly() -> None:
    gateway, _ = make_stage_gateway(None)
    (clip,) = (await gateway.get_timeline()).clips
    assert clip.source_path == ""
    with pytest.raises(StageFailure, match="No camera original"):
        await gateway.locate_layers(clip)
