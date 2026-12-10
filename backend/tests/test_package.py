"""Opening a shot folder, and the pre-flight check on what it holds."""

import json
import shutil
import subprocess
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import MARKED_CLIP
from vp_studio.adapters.package.loader import PackageError, load_package
from vp_studio.adapters.package.proxies import ProxyBuilder
from vp_studio.adapters.package.web_pictures import web_picture
from vp_studio.container import Container
from vp_studio.domain.enums import InputStatus, KeyframeSource, StageKey, TimelineSource
from vp_studio.domain.errors import InvalidStateError, NotFoundError
from vp_studio.domain.models import Clip, ClipInputs, JobOptions, Resolution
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
    for folder, file_name in (
        ("01_plate", "plate.mov"),
        ("03_unreal", "camera.fbx"),
        ("04_lumen", "lumen.mov"),
    ):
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
    assert check.missing == ["Matte", "Length (from plate)"]


def test_only_what_the_models_and_the_composite_use_is_needed(tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001", unreal_take="")
    (tmp_path / "shots" / "A_0001" / "03_unreal" / "camera.fbx").unlink()
    package = load_package(str(tmp_path))
    check = preflight.check_clip(package.timeline, package.timeline.clips[0])

    # No Unreal take and no camera track: neither is read, so the shot can still be sent.
    assert check.ready
    assert statuses(check)["unreal_take"] is InputStatus.OPTIONAL
    assert statuses(check)["camera_track"] is InputStatus.OPTIONAL
    assert statuses(check)["background"] is InputStatus.OK


def test_a_shot_without_its_background_video_cannot_be_sent(tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001")
    (tmp_path / "shots" / "A_0001" / "04_lumen" / "lumen.mov").unlink()
    package = load_package(str(tmp_path))
    check = preflight.check_clip(package.timeline, package.timeline.clips[0])

    assert check.missing == ["Background video"]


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
    make_shot(tmp_path, "A_0002", matte=False)
    await container.jobs.submit([MARKED_CLIP], JobOptions())  # a job that the import must stop
    preview = await container.package.load(str(tmp_path))

    assert [shot.ready for shot in preview.shots] == [True, False]
    assert container.jobs.list_jobs() == []
    with pytest.raises(InvalidStateError, match="Missing: matte"):
        await container.jobs.submit(["clip_02"], JobOptions())

    assert await container.package.known_takes() == ["Set/Take_01"]
    matte = tmp_path / "shots" / "A_0001" / "02_matte" / "matte.mov"
    fixed = await container.timeline.set_inputs("clip_02", ClipInputs(matte_path=str(matte)))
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


def test_reset_keeps_the_open_folder_and_undoes_the_changes(
    client: TestClient, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001", marked=False)
    assert client.post("/api/package/load", json={"path": str(tmp_path)}).status_code == 200
    (clip,) = client.get("/api/timeline").json()["clips"]
    marked = client.post(f"/api/timeline/clips/{clip['id']}/mark", json={"marked": True})
    assert marked.status_code == 200 and marked.json()["status"] == "marked"

    assert client.post("/api/reset").status_code == 204
    timeline = client.get("/api/timeline").json()
    assert timeline["source"] == "package"  # still the folder, not the demo timeline
    assert [shot["status"] for shot in timeline["clips"]] == ["untouched"]
    assert client.get("/api/jobs").json() == []


def test_a_shot_folder_that_is_a_link_still_serves_its_files(
    client: TestClient, tmp_path: Path
) -> None:
    package, elsewhere = tmp_path / "package", tmp_path / "elsewhere"
    make_shot(package, "A_0001")
    (elsewhere / "B_0002").mkdir(parents=True)
    (elsewhere / "B_0002" / "still.png").write_bytes(b"k")
    (elsewhere / "secret.txt").write_bytes(b"s")
    (package / "B_0002").symlink_to(elsewhere / "B_0002", target_is_directory=True)

    assert client.post("/api/package/load", json={"path": str(package)}).status_code == 200
    assert client.get("/api/package/media/B_0002/still.png").content == b"k"
    assert client.get("/api/package/media/B_0002/../secret.txt").status_code == 404
    assert client.post("/api/package/inspect", json={"path": "/no/such/folder"}).status_code == 400


def test_a_folder_keyframe_is_found_with_its_frame(tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001")
    package = load_package(str(tmp_path))
    (clip,) = package.timeline.clips

    assert clip.keyframe_frame == 50  # 01:00:12:00 is 2 s after 01:00:10:00 at 25 fps
    check = preflight.check_clip(package.timeline, clip)
    assert statuses(check)["keyframe"] is InputStatus.OK


async def test_a_shot_sent_with_its_own_still_waits_for_an_import(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001", keyframe=False)
    await container.package.load(str(tmp_path))
    own_still = JobOptions(keyframe_source=KeyframeSource.PATH_TRACED)

    with pytest.raises(InvalidStateError, match="Missing: pt keyframe"):
        await container.jobs.submit(["clip_01"], own_still)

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

    (job,) = await container.jobs.submit(["clip_01"], own_still)
    await container.jobs.wait_until_idle()
    assert job.delivered
    assert any(
        "imported path-traced keyframe (frame 25, 0 to 99)" in line.message for line in job.logs
    )

    after = await container.timeline.remove_keyframe("clip_01")
    assert statuses(after)["keyframe"] is InputStatus.OPTIONAL
    assert after.ready  # TraceLift can still make the keyframe
    assert after.missing_for(KeyframeSource.PATH_TRACED) == ["PT keyframe"]
    assert not Path(clip.keyframe_path or "x").exists()


async def test_a_tracelift_keyframe_needs_no_import(container: Container, tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001", keyframe=False)
    await container.package.load(str(tmp_path))
    (job,) = await container.jobs.submit(["clip_01"], JobOptions())  # TraceLift is the default
    await container.jobs.wait_until_idle()
    assert job.delivered


async def test_the_folder_still_stands_in_for_the_tracelift_keyframe(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001")
    await container.package.load(str(tmp_path))
    # The folder's still shows frame 50, so it stands in only when that frame is chosen.
    await container.timeline.choose_keyframe_frame("clip_01", 50)
    (job,) = await container.jobs.submit(["clip_01"], JobOptions())
    await container.jobs.wait_until_idle()
    details = {item.label: item.value for item in job.stage(StageKey.KEYFRAME).details}
    assert details["Keyframe"] == "A_keyframe_01-00-12-00_pathtrace.exr"
    assert details["Given"].endswith("frame 50 (0 to 99)")


async def test_the_keyframe_frame_can_be_chosen_on_the_timeline(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001")
    await container.package.load(str(tmp_path))
    (clip,) = (await container.timeline.get()).clips
    assert clip.generation_frame == 0  # until a frame is chosen
    with pytest.raises(InvalidStateError, match="outside"):
        await container.timeline.choose_keyframe_frame("clip_01", 100)

    clip = await container.timeline.choose_keyframe_frame("clip_01", 9)
    assert (clip.generation_frame, clip.keyframe_frame) == (9, 50)  # the still keeps its frame

    (job,) = await container.jobs.submit(["clip_01"], JobOptions())
    await container.jobs.wait_until_idle()
    details = {item.label: item.value for item in job.stage(StageKey.KEYFRAME).details}
    assert details["Given"].endswith("frame 9 (0 to 99)")
    assert job.keyframe is not None and job.keyframe.frame_index == 9
    # The folder's still shows frame 50, so it does not stand in for frame 9.
    assert details.get("Keyframe") != "A_keyframe_01-00-12-00_pathtrace.exr"


async def test_one_frame_of_the_background_is_served_small(
    container: Container, tmp_path: Path
) -> None:
    video = tmp_path / "lumen.mov"
    made = subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1280x720:rate=25",
         "-frames:v", "10", str(video)],
        check=False,
    )  # fmt: skip
    if made.returncode != 0:
        pytest.skip("ffmpeg cannot make the test video here")
    with pytest.raises(NotFoundError, match="no background video"):
        await container.timeline.background_frame("clip_01", 4)
    await container.resolve.set_clip_inputs("clip_01", {"lumen_path": str(video)})

    picture = await container.timeline.background_frame("clip_01", 4)
    assert picture.read_bytes()[:2] == b"\xff\xd8" and picture.stat().st_size < 200_000
    assert await container.timeline.background_frame("clip_01", 4) == picture  # kept
    with pytest.raises(NotFoundError, match="outside"):
        await container.timeline.background_frame("clip_01", 9999)


def test_a_jobs_own_result_gets_web_copies(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is needed to make the test videos")

    def video(name: str, source: str) -> Path:
        path = tmp_path / name
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"{source}size=320x180:rate=25",
             "-frames:v", "5", str(path)],
            check=True,
        )  # fmt: skip
        return path

    plate, new_background = video("plate.mov", "testsrc="), video("new_bg.mov", "testsrc2=")
    video("plate_matte.mov", "color=c=white:")
    clip = Clip(
        id="clip_01", name="A_0001", set_name="Set", scene="none", camera="A",
        start_frame=0, frame_count=5, resolution=Resolution(width=320, height=180),
        colourspace="Rec.709", codec="x", bit_depth=10, source_path=str(plate),
        unreal_take="", matte_path=str(tmp_path / "plate_matte.mov"),
    )  # fmt: skip
    made = ProxyBuilder(tmp_path / "web").build_result("tl", clip, "job_1", new_background, 25)
    assert made is not None
    videos, stills = made
    # Both keyframe choices show this job's result, and the plate is composited over it.
    assert set(videos) == set(stills) == {"result_image_lora", "result_path_traced", "comp_v2"}
    assert "/A_0001/jobs/job_1/" in videos["comp_v2"]
    assert (
        ProxyBuilder(tmp_path / "web").build_result("tl", clip, "j", tmp_path / "no.mov", 25)
        is None
    )


def test_with_a_real_model_the_folders_reference_is_not_shown_as_the_result(
    tmp_path: Path,
) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is needed to make the test videos")
    shot = tmp_path / "shots" / "A_0001"
    for layer, source in (
        ("plate", "testsrc="),
        ("lumen", "testsrc2="),
        ("pathtrace", "rgbtestsrc="),
    ):
        (shot / layer).mkdir(parents=True)
        subprocess.run(
            ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"{source}size=320x180:rate=25",
             "-frames:v", "5", str(shot / layer / f"A_0001_{layer}.mov")],
            check=True,
        )  # fmt: skip
    (shot / "shot.json").write_text(json.dumps({"shot": "A_0001", "fps": 25, "frames": 5}))

    def views(stand_in: bool) -> set[str]:
        package = load_package(tmp_path / "shots")
        ProxyBuilder(tmp_path / f"web{stand_in}", stand_in_results=stand_in).build(package, 25)
        return set(package.timeline.clips[0].videos)

    assert {"result_image_lora", "result_path_traced"} <= views(True)
    real = views(False)
    assert "lumen" in real and not any(view.startswith("result") for view in real)


def test_a_keyframe_is_shown_as_a_small_copy(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is needed to make the test picture")
    big = tmp_path / "keyframe.png"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=size=1920x1056",
         "-frames:v", "1", str(big)],
        check=True,
    )  # fmt: skip
    small = web_picture(big, tmp_path / "web")
    assert small.suffix == ".jpg" and small.stat().st_size < big.stat().st_size
    assert web_picture(big, tmp_path / "web") == small  # made once
    # What cannot be made smaller is shown as it is.
    other = tmp_path / "keyframe.exr"
    other.write_bytes(b"x")
    assert web_picture(other, tmp_path / "web") == other


def test_choosing_the_keyframe_frame_over_http(client: TestClient) -> None:
    url = "/api/timeline/clips/clip_01/keyframe-frame"
    done = client.patch(url, json={"frame_index": 30})
    assert done.status_code == 200
    assert done.json()["generation_frame"] == 30
    assert client.patch(url, json={"frame_index": 5000}).status_code == 409
    assert client.patch(url, json={"frame_index": -1}).status_code == 422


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
    assert (keyframe["status"], keyframe["detail"]) == ("ok", "pt.png, frame 62 (0 to 124)")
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
    assert shot.missing == ["Format (from plate)"]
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


def test_a_minimal_folder_is_read_from_its_short_shot_file(tmp_path: Path) -> None:
    shot = tmp_path / "A_0001"
    for folder, file_name in (
        ("plate", "A_0001_plate.mov"),
        ("matte", "A_0001_matte.mov"),
        ("lumen", "A_0001_lumen.mov"),
        ("keyframe", "A_0001_keyframe_lumen.png"),
        ("keyframe", "A_0001_keyframe_pathtrace.png"),
        ("pathtrace", "A_0001_pathtrace.mov"),
    ):
        (shot / folder).mkdir(parents=True, exist_ok=True)
        (shot / folder / file_name).write_bytes(b"x")
    (shot / "shot.json").write_text(
        json.dumps({"fps": 24, "frames": 125, "keyframe_frame": 62, "set": "Day_Lumen"}),
        encoding="utf-8",
    )

    package = load_package(str(tmp_path))
    (clip,) = package.timeline.clips
    check = preflight.check_clip(package.timeline, clip)

    assert (package.timeline.fps, clip.frame_count, clip.keyframe_frame) == (24, 125, 62)
    assert clip.set_name == "Day_Lumen" and clip.unreal_take == ""
    assert clip.background_frame_path and clip.background_frame_path.endswith("_lumen.png")
    assert clip.keyframe_path and clip.model_output_path
    # No Unreal folder, no camera track, no depth or normals: nothing the pipeline needs.
    needed = ("plate", "matte", "background", "keyframe", "frame_range")
    assert all(statuses(check)[key] is InputStatus.OK for key in needed)
    assert check.missing == ["Format (from plate)"]  # these stand-in files are not video
