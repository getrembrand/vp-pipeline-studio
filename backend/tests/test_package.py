"""Opening a shot folder, and the pre-flight check on what it holds."""

import json
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import MARKED_CLIP
from vp_studio.adapters.package.loader import PackageError, load_package
from vp_studio.container import Container
from vp_studio.domain.enums import InputStatus, KeyframeSource, TimelineSource
from vp_studio.domain.errors import InvalidStateError
from vp_studio.domain.models import Clip, ClipInputs, JobOptions
from vp_studio.services import preflight

pytestmark = pytest.mark.anyio

META = {
    "timecode_in": "01:00:10:00",
    "frame_count": 100,
    "resolution": "1920x1080",
    "colourspace": "Rec.709",
    "codec": "Apple ProRes 422 HQ",
    "bit_depth": 10,
    "unreal_take": "Set/Take_01",
    "marked": True,
}


def make_shot(
    root: Path, name: str, *, matte: bool = True, keyframe: bool = True, **meta: object
) -> None:
    shot = root / "shots" / name
    for folder, file_name in (("01_plate", "plate.mov"), ("03_unreal", "camera.fbx")):
        (shot / folder).mkdir(parents=True)
        (shot / folder / file_name).write_bytes(b"x")
    (shot / "02_matte").mkdir()
    if matte:
        (shot / "02_matte" / "matte.mov").write_bytes(b"x")
    (shot / "05_keyframe").mkdir()
    if keyframe:
        (shot / "05_keyframe" / "A_keyframe_01-00-12-00_pathtrace.exr").write_bytes(b"x")
    (shot / "08_comp").mkdir()
    (shot / "08_comp" / "comp_v2.mp4").write_bytes(b"x")
    (shot / "09_meta.json").write_text(json.dumps({**META, **meta}), encoding="utf-8")


def statuses(check: preflight.ClipPreflight) -> dict[str, InputStatus]:
    return {item.key: item.status for item in check.checks}


def test_a_complete_shot_is_ready(tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001")
    package = load_package(str(tmp_path))
    (clip,) = package.timeline.clips

    assert package.timeline.source is TimelineSource.PACKAGE
    assert (clip.name, clip.start_frame, clip.frame_count) == ("A_0001", 90250, 100)
    assert clip.videos == {"comp_v2": "/api/package/media/shots/A_0001/08_comp/comp_v2.mp4"}
    assert preflight.check_clip(package.timeline, clip).ready


def test_gaps_are_named_and_do_not_stop_the_import(tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001", matte=False, unreal_take="", frame_count=0)
    package = load_package(str(tmp_path))
    check = preflight.check_clip(package.timeline, package.timeline.clips[0])

    assert not check.ready
    assert check.missing == ["Matte", "Unreal take", "Frame range"]


def test_shots_without_a_timecode_follow_each_other(tmp_path: Path) -> None:
    for name in ("B_0002", "A_0001"):
        make_shot(tmp_path, name, timecode_in=None)
    (tmp_path / "manifest.json").write_text(
        json.dumps({"fps": 24, "shots": ["B_0002", "A_0001"]}), encoding="utf-8"
    )
    first, second = load_package(str(tmp_path)).timeline.clips
    assert (first.name, first.start_frame) == ("B_0002", 86400)
    assert (second.name, second.start_frame) == ("A_0001", 86500)


def test_a_folder_without_shots_is_refused(tmp_path: Path) -> None:
    with pytest.raises(PackageError, match="No shots found"):
        load_package(str(tmp_path))


async def test_demo_timeline_inputs_are_assumed_not_checked(container: Container) -> None:
    checks = await container.timeline.preflight()
    assert all(check.ready for check in checks)
    assert statuses(checks[0])["plate"] is InputStatus.ASSUMED


async def test_only_ready_shots_can_be_sent_and_a_fix_unblocks_them(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001")
    make_shot(tmp_path, "A_0002", unreal_take="")
    await container.jobs.submit([MARKED_CLIP], JobOptions())  # a job that the import must stop
    preview = await container.package.load(str(tmp_path))

    assert [shot.ready for shot in preview.shots] == [True, False]
    assert container.jobs.list_jobs() == []
    with pytest.raises(InvalidStateError, match="Missing: unreal take"):
        await container.jobs.submit(["clip_02"], JobOptions())

    assert await container.package.known_takes() == ["Set/Take_01"]
    fixed = await container.timeline.set_inputs("clip_02", ClipInputs(unreal_take="Set/Take_01"))
    assert fixed.ready
    (job,) = await container.jobs.submit(["clip_02"], JobOptions())
    await container.jobs.wait_until_idle()
    assert job.delivered

    await container.jobs.reset()
    assert (await container.timeline.get()).source is TimelineSource.SEED


def test_folder_import_over_http(client: TestClient, tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001")
    body = {"path": str(tmp_path)}

    preview = client.post("/api/package/inspect", json=body)
    assert preview.status_code == 200 and preview.json()["shots"][0]["ready"]
    assert client.get("/api/timeline").json()["source"] == "seed"  # inspecting changes nothing

    assert client.post("/api/package/load", json=body).status_code == 200
    assert client.get("/api/timeline").json()["source"] == "package"
    assert client.get("/api/package/media/shots/A_0001/08_comp/comp_v2.mp4").content == b"x"
    assert client.get("/api/package/media/../outside.txt").status_code == 404
    assert client.post("/api/package/inspect", json={"path": "/no/such/folder"}).status_code == 400


def test_a_folder_keyframe_is_found_with_its_frame(tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001")
    package = load_package(str(tmp_path))
    (clip,) = package.timeline.clips

    assert clip.keyframe_frame == 50  # 01:00:12:00 is 2 s after 01:00:10:00 at 25 fps
    check = preflight.check_clip(package.timeline, clip)
    assert statuses(check)["keyframe"] is InputStatus.OK


async def test_a_shot_without_a_keyframe_waits_for_an_import(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001", keyframe=False)
    await container.package.load(str(tmp_path))

    with pytest.raises(InvalidStateError, match="Missing: pt keyframe"):
        await container.jobs.submit(["clip_01"], JobOptions())

    async def upload() -> AsyncIterator[bytes]:
        yield b"picture"

    check = await container.timeline.import_keyframe(
        "clip_01", "../A_0001_01-00-11-00_pt.png", upload(), None
    )
    clip = await container.resolve.get_clip("clip_01")
    assert check.ready and clip.keyframe_frame == 25
    assert Path(clip.keyframe_path or "").read_bytes() == b"picture"
    assert Path(clip.keyframe_path or "").name == "A_0001_01-00-11-00_pt.png"  # no "../"
    assert clip.keyframe_url and clip.keyframe_url.startswith("/api/timeline/clips/clip_01/")

    (job,) = await container.jobs.submit(["clip_01"], JobOptions())
    await container.jobs.wait_until_idle()
    assert job.delivered
    assert any(
        "imported path-traced keyframe (frame 26 of 100)" in line.message for line in job.logs
    )

    assert not (await container.timeline.remove_keyframe("clip_01")).ready
    assert not Path(clip.keyframe_path or "x").exists()


async def test_the_image_model_keyframe_needs_no_import(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001", keyframe=False)
    await container.package.load(str(tmp_path))
    options = JobOptions(keyframe_source=KeyframeSource.IMAGE_LORA)
    (job,) = await container.jobs.submit(["clip_01"], options)
    await container.jobs.wait_until_idle()
    assert job.delivered


async def test_a_keyframe_must_be_a_still_inside_the_shot(container: Container) -> None:
    async def upload() -> AsyncIterator[bytes]:
        yield b"x"

    with pytest.raises(InvalidStateError, match="still image"):
        await container.timeline.import_keyframe("clip_01", "clip.mov", upload(), None)
    with pytest.raises(InvalidStateError, match="outside"):
        await container.timeline.import_keyframe("clip_01", "frame.png", upload(), 500)


def test_keyframe_import_over_http(client: TestClient) -> None:
    url = "/api/timeline/clips/clip_01/keyframe"
    before = client.get("/api/timeline/preflight").json()[0]["checks"]
    assert {c["key"]: c["status"] for c in before}["keyframe"] == "assumed"

    done = client.put(url, params={"filename": "pt.png", "frame_index": 62}, content=b"png")
    assert done.status_code == 200
    keyframe = {c["key"]: c for c in done.json()["checks"]}["keyframe"]
    assert (keyframe["status"], keyframe["detail"]) == ("ok", "pt.png, frame 63 of 125")
    assert client.get(f"{url}/file").content == b"png"

    assert client.delete(url).status_code == 200
    assert client.get(f"{url}/file").status_code == 404


def make_delivered_shot(root: Path, name: str) -> None:
    files = {
        "plate": f"{name}_plate.mov",
        "matte": f"{name}_matte.mov",
        "comp": f"{name}_comp_onset_live.mov",
        "lumen": f"{name}_lumen.mov",
        "pathtrace": f"{name}_pathtrace.mov",
        "keyframe": f"{name}_keyframe_09-21-12-15_pathtrace.png",
        "unreal": f"{name}_camera_track.csv",
    }
    for folder, file_name in files.items():
        (root / name / folder).mkdir(parents=True)
        (root / name / folder / file_name).write_bytes(b"x")
    info = {
        "fps": 25,
        "take_sequence": "/Game/Takes/Take_04",
        "delivered_range": {"frames": 125},
        "keyframe": {"frame_index_in_videos": 62},
        "lumen": {"map": "/Game/Maps/Night_Lumen"},
    }
    (root / name / "unreal" / f"{name}_unreal_render_info.json").write_text(json.dumps(info))


async def test_a_delivered_folder_opens_and_its_path_trace_is_the_model_output(
    container: Container, tmp_path: Path
) -> None:
    make_delivered_shot(tmp_path, "B_B001_0004")
    (tmp_path / "_provenance").mkdir()  # a folder without a plate is not a shot
    preview = await container.package.load(str(tmp_path))
    (shot,) = preview.shots
    clip = await container.resolve.get_clip("clip_01")

    # The files here are not real video, so their format cannot be read and no web copy
    # can be made. Everything else is found, and the import still works.
    assert shot.missing == ["Format"]
    assert (clip.name, clip.frame_count, clip.keyframe_frame) == ("B_B001_0004", 125, 62)
    assert (clip.unreal_take, clip.set_name) == ("/Game/Takes/Take_04", "Night_Lumen")
    assert clip.model_output_path == str(
        tmp_path / "B_B001_0004/pathtrace/B_B001_0004_pathtrace.mov"
    )
    assert clip.videos == {}


def test_a_keyframe_name_is_read_against_the_camera_timecode() -> None:
    from vp_studio.domain.models import Resolution
    from vp_studio.services.keyframe_store import frame_from_name

    # On the app's timeline the shot starts at 01:00:05:00; the camera says 09:21:10:03.
    clip = Clip(
        id="clip_02", name="B_B001_0004", set_name="", scene="none", camera="B",
        start_frame=90125, frame_count=125, resolution=Resolution(width=1920, height=1080),
        colourspace="Rec.709", source_path="plate.mov", unreal_take="take",
        source_timecode="09:21:10:03",
    )  # fmt: skip
    assert frame_from_name("B_B001_0004_keyframe_09-21-12-15_pathtrace.png", clip, 25) == 62
    assert frame_from_name("frame_01-00-06-00.png", clip, 25) == 25  # timeline position
