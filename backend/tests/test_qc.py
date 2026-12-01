from vp_studio.domain.models import Clip, OutputSpec, Resolution
from vp_studio.domain.timecode import frames_to_timecode
from vp_studio.services import qc

FPS = 25


def make_clip() -> Clip:
    return Clip(
        id="c1",
        name="A_A002_0009",
        set_name="Set",
        scene="villa_day",
        camera="A",
        start_frame=90125,
        frame_count=150,
        resolution=Resolution(width=1920, height=1080),
        colourspace="Rec.709",
        source_path="/x/A_A002_0009.mov",
        unreal_take="Set/UE/A002_0009",
    )


def matching_output(clip: Clip, **overrides: object) -> OutputSpec:
    values = {
        "path": "/out/a.mov",
        "start_frame": clip.start_frame,
        "frame_count": clip.frame_count,
        "fps": FPS,
        "resolution": clip.resolution,
        "colourspace": clip.colourspace,
        "codec": clip.codec,
        "bit_depth": clip.bit_depth,
    }
    return OutputSpec(**{**values, **overrides})


def test_timecode_conversion() -> None:
    assert frames_to_timecode(90000, 25) == "01:00:00:00"
    assert frames_to_timecode(90125, 25) == "01:00:05:00"
    assert frames_to_timecode(24, 25) == "00:00:00:24"


def test_matching_output_passes_every_check() -> None:
    clip = make_clip()
    checks = qc.run_delivery_checks(clip, matching_output(clip), FPS)
    assert len(checks) == 7
    assert qc.all_passed(checks)


def test_one_missing_frame_fails_only_the_frame_count_check() -> None:
    clip = make_clip()
    checks = qc.run_delivery_checks(clip, matching_output(clip, frame_count=149), FPS)
    failed = [check.key for check in checks if not check.passed]
    assert failed == ["frame_count"]
    assert "expected 150, got 149" in qc.describe_failures(checks)


def test_wrong_resolution_and_colourspace_are_both_reported() -> None:
    clip = make_clip()
    output = matching_output(
        clip, resolution=Resolution(width=1280, height=720), colourspace="sRGB"
    )
    failed = {check.key for check in qc.run_delivery_checks(clip, output, FPS) if not check.passed}
    assert failed == {"resolution", "colourspace"}


def test_wrong_codec_and_bit_depth_are_both_reported() -> None:
    clip = make_clip()
    output = matching_output(clip, codec="H.264", bit_depth=8)
    checks = qc.run_delivery_checks(clip, output, FPS)
    assert {check.key for check in checks if not check.passed} == {"codec", "bit_depth"}
    assert "Bit depth: expected 10-bit, got 8-bit" in qc.describe_failures(checks)
