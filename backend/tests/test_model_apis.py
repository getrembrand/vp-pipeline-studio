"""TraceLift's stand-in, and the HTTP adapters of both models against a fake server."""

import asyncio
import importlib.util
import json
import shutil
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any

import httpx
import pytest

from vp_studio.adapters.model.qwen_lora import QwenLoraKeyframeClient
from vp_studio.adapters.model.rembrand_http import RembrandHttpModelClient
from vp_studio.adapters.model.simulated_keyframe import SimulatedTraceLift
from vp_studio.adapters.model.tracelift_http import TraceLiftHttpClient
from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import KeyframeSource
from vp_studio.domain.errors import ModelError
from vp_studio.domain.models import Keyframe, Resolution
from vp_studio.ports.model_client import KeyframeRequest, PropagationRequest

pytestmark = pytest.mark.anyio
HD = Resolution(width=1920, height=1080)


def keyframe_request(**changes: Any) -> KeyframeRequest:
    values: dict[str, Any] = {
        "job_id": "job_1",
        "shot": "A_CAM1_t4",
        "background_image": "/shots/A_CAM1_t4/keyframe/A_CAM1_t4_lumen.png",
        "background_video": "/shots/A_CAM1_t4/lumen/A_CAM1_t4_lumen.mov",
        "frame_index": 62,
        "output_path": "/out/A_CAM1_t4_v01_keyframe.exr",
    }
    return KeyframeRequest(**{**values, **changes})


def propagation_request() -> PropagationRequest:
    return PropagationRequest(
        job_id="job_1",
        shot="A",
        background_video="/shots/A/lumen.mov",
        keyframe=Keyframe(path="/out/key.exr", frame_index=62, source=KeyframeSource.IMAGE_LORA),
        start_frame=90000,
        frame_count=125,
        fps=25,
        resolution=HD,
        colourspace="Rec.709",
        codec="Apple ProRes 422 HQ",
        bit_depth=10,
        output_path="/out/bg.mov",
        reference_output="/shots/A/pathtrace.mov",
    )


class Progress:
    def __init__(self) -> None:
        self.seen: list[tuple[float, str]] = []

    async def __call__(self, fraction: float, message: str) -> None:
        self.seen.append((fraction, message))


class FakeModelServer:
    """Answers like the proposed model API: a job is made, then asked about."""

    def __init__(self, *answers: dict[str, Any], create_status: int = 202) -> None:
        self._answers = list(answers)
        self._create_status = create_status
        self.calls: list[tuple[str, str]] = []
        self.sent: dict[str, Any] = {}
        self.authorization: str | None = None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append((request.method, request.url.path))
        self.authorization = request.headers.get("authorization")
        if request.method == "POST":
            self.sent = json.loads(request.content)
            return httpx.Response(self._create_status, json={"id": "j1"})
        if request.method == "DELETE":
            return httpx.Response(204)
        answer = self._answers.pop(0) if len(self._answers) > 1 else self._answers[0]
        return httpx.Response(200, json=answer)

    @property
    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


# ------------------------------------------------------------------ the stand-in


async def test_the_stand_in_hands_back_the_folders_path_traced_still() -> None:
    progress = Progress()
    model = SimulatedTraceLift(SimulationClock(speed=0))
    keyframe = await model.generate_keyframe(
        keyframe_request(reference_output="/shots/A/keyframe/A_pathtrace.png"), progress
    )
    assert keyframe == Keyframe(
        path="/shots/A/keyframe/A_pathtrace.png",
        frame_index=62,
        source=KeyframeSource.IMAGE_LORA,
    )
    assert "frame 62 of the original background" in progress.seen[0][1]


async def test_the_stand_in_never_invents_a_keyframe_for_real_footage() -> None:
    model = SimulatedTraceLift(SimulationClock(speed=0))
    with pytest.raises(ModelError, match="TraceLift has not returned a keyframe"):
        await model.generate_keyframe(keyframe_request(needs_real_output=True), Progress())


# ------------------------------------------------------------------ TraceLift over HTTP


async def test_tracelift_sends_the_request_and_returns_the_keyframe() -> None:
    server = FakeModelServer(
        {"state": "running", "progress": 0.4, "message": "Pass 11 of 28"},
        {"state": "succeeded", "output": {"path": "/nas/out/key.exr", "frame_index": 62}},
    )
    progress = Progress()
    model = TraceLiftHttpClient(
        "https://models.test/", "secret", poll_seconds=0.001, transport=server.transport
    )

    keyframe = await model.generate_keyframe(
        keyframe_request(reference_output="/shots/A/still.png"), progress
    )

    assert (keyframe.path, keyframe.frame_index) == ("/nas/out/key.exr", 62)
    assert keyframe.source is KeyframeSource.IMAGE_LORA
    assert server.calls == [
        ("POST", "/v1/tracelift/keyframes"),
        ("GET", "/v1/tracelift/keyframes/j1"),
        ("GET", "/v1/tracelift/keyframes/j1"),
    ]
    assert server.authorization == "Bearer secret"
    # The model is given the original background frame and the shot's set (one LoRA per
    # scene), and nothing else about the shot.
    assert server.sent == {
        "job_id": "job_1",
        "shot": "A_CAM1_t4",
        "set_name": "",
        "background_image": "/shots/A_CAM1_t4/keyframe/A_CAM1_t4_lumen.png",
        "background_video": "/shots/A_CAM1_t4/lumen/A_CAM1_t4_lumen.mov",
        "frame_index": 62,
        "output_path": "/out/A_CAM1_t4_v01_keyframe.exr",
    }
    assert progress.seen == [(0.4, "Pass 11 of 28")]


async def test_a_failed_tracelift_job_stops_with_its_reason() -> None:
    server = FakeModelServer({"state": "failed", "error": "out of memory"})
    model = TraceLiftHttpClient("https://models.test", "", transport=server.transport)
    with pytest.raises(ModelError, match="TraceLift failed: out of memory"):
        await model.generate_keyframe(keyframe_request(), Progress())


async def test_a_refused_request_is_a_model_error() -> None:
    server = FakeModelServer(create_status=503)
    model = TraceLiftHttpClient("https://models.test", "", transport=server.transport)
    with pytest.raises(ModelError, match="HTTP 503"):
        await model.generate_keyframe(keyframe_request(), Progress())


async def test_a_job_that_never_ends_is_given_up() -> None:
    server = FakeModelServer({"state": "running", "progress": 0.1})
    model = TraceLiftHttpClient(
        "https://models.test",
        "",
        poll_seconds=0.001,
        timeout_seconds=0.003,
        transport=server.transport,
    )
    with pytest.raises(ModelError, match="did not finish"):
        await model.generate_keyframe(keyframe_request(), Progress())


async def test_cancelling_here_cancels_the_job_at_the_model() -> None:
    server = FakeModelServer({"state": "running", "progress": 0.1})
    model = TraceLiftHttpClient(
        "https://models.test", "", poll_seconds=0.01, transport=server.transport
    )
    task = asyncio.create_task(model.generate_keyframe(keyframe_request(), Progress()))
    await asyncio.sleep(0.05)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert server.calls[-1] == ("DELETE", "/v1/tracelift/keyframes/j1")


def test_the_real_adapters_need_an_address() -> None:
    with pytest.raises(ValueError, match="VPS_TRACELIFT_API_URL"):
        TraceLiftHttpClient("", "")
    with pytest.raises(ValueError, match="VPS_REMBRAND_API_URL"):
        RembrandHttpModelClient("", "")


# ------------------------------------------------------------------ the video model over HTTP


async def test_propagation_returns_what_the_model_says_it_wrote() -> None:
    server = FakeModelServer(
        {"state": "queued"},
        {
            "state": "succeeded",
            "output": {"path": "/nas/out/bg.mov", "frame_count": 124, "codec": "H.264"},
        },
    )
    model = RembrandHttpModelClient(
        "https://models.test", "", poll_seconds=0.001, transport=server.transport
    )

    output = await model.propagate(propagation_request(), Progress())

    # What the model reports is passed on as it is, so the delivery checks can refuse it.
    assert (output.path, output.frame_count, output.codec) == ("/nas/out/bg.mov", 124, "H.264")
    # What it leaves out is taken to be what was asked for.
    assert (output.start_frame, output.fps, output.bit_depth) == (90000, 25, 10)
    assert server.calls[0] == ("POST", "/v1/propagations")
    # The model is given the keyframe, the original background video and how to deliver.
    assert set(server.sent) == {
        "job_id", "shot", "keyframe", "background_video", "output_path",
        "resolution", "colourspace",  # how to deliver: the size, and tagged or not
    }  # fmt: skip
    assert server.sent["keyframe"]["path"] == "/out/key.exr"
    assert server.sent["background_video"] == "/shots/A/lumen.mov"


async def test_a_propagation_without_an_output_file_is_refused() -> None:
    server = FakeModelServer({"state": "succeeded", "output": {}})
    model = RembrandHttpModelClient("https://models.test", "", transport=server.transport)
    with pytest.raises(ModelError, match="named no output file"):
        await model.propagate(propagation_request(), Progress())


def test_each_model_is_switched_on_by_its_own_setting() -> None:
    from vp_studio.config import Settings
    from vp_studio.container import build_container

    container = build_container(
        Settings(
            keyframe_backend="tracelift",
            tracelift_api_url="https://models.test",
            simulation_speed=0,
            _env_file=None,
        )
    )
    assert container.keyframe_model.name == "TraceLift API"
    assert container.model.name == "Placeholder for LTX Ripple"  # still the placeholder


# --- TraceLift run on this machine: the per-scene LoRAs -------------------------------

_FAKE_RUNNER = """
import argparse, sys
p = argparse.ArgumentParser()
for name in ("--lora", "--input", "--out", "--models"):
    p.add_argument(name)
a = p.parse_args()
if "fail" in a.input:
    print("This GPU has 16 GB. The model needs at least 48 GB.", file=sys.stderr)
    raise SystemExit(2)
print("PHASE Loading the model", flush=True)
for i in (1, 2):
    print("STEP", i, 2, flush=True)
open(a.out, "w").write(a.lora + "|" + a.input)
print("DONE", a.out, flush=True)
"""


def _qwen_client(tmp_path: Path) -> QwenLoraKeyframeClient:
    lora_dir = tmp_path / "tracelift"
    (lora_dir / "loras").mkdir(parents=True)
    (lora_dir / "loras" / "day.safetensors").write_bytes(b"x")
    (lora_dir / "loras.json").write_text(
        json.dumps({"Set_Day": "day.safetensors", "Set_Gone": "gone.safetensors"})
    )
    runner = tmp_path / "runner.py"
    runner.write_text(_FAKE_RUNNER)
    return QwenLoraKeyframeClient(
        python=Path(sys.executable),
        runner=runner,
        lora_dir=lora_dir,
        base_model_dir=tmp_path / "base",
        output_dir=tmp_path / "out",
    )


def _qwen_request(tmp_path: Path, set_name: str, image: str = "lumen.png") -> KeyframeRequest:
    return KeyframeRequest(
        job_id="job_1",
        shot="A_0001",
        set_name=set_name,
        background_image=str(tmp_path / image),
        background_video=str(tmp_path / "lumen.mov"),
        frame_index=62,
        output_path="unused",
    )


async def test_the_lora_of_the_shots_set_makes_the_keyframe(tmp_path: Path) -> None:
    seen: list[tuple[float, str]] = []

    async def progress(fraction: float, message: str) -> None:
        seen.append((fraction, message))

    client = _qwen_client(tmp_path)
    keyframe = await client.generate_keyframe(_qwen_request(tmp_path, "Set_Day"), progress)

    assert keyframe.frame_index == 62 and keyframe.source is KeyframeSource.IMAGE_LORA
    lora, given = Path(keyframe.path).read_text().split("|")
    assert lora.endswith("loras/day.safetensors") and given.endswith("lumen.png")
    assert seen[-1][1].endswith("step 2 of 2")
    assert [fraction for fraction, _ in seen] == sorted(fraction for fraction, _ in seen)


async def test_a_shot_without_a_lora_for_its_set_is_refused(tmp_path: Path) -> None:
    async def progress(_fraction: float, _message: str) -> None:
        return None

    client = _qwen_client(tmp_path)
    with pytest.raises(ModelError, match="No LoRA is listed"):
        await client.generate_keyframe(_qwen_request(tmp_path, "Set_Other"), progress)
    with pytest.raises(ModelError, match="not on this machine"):
        await client.generate_keyframe(_qwen_request(tmp_path, "Set_Gone"), progress)


async def test_what_the_model_says_when_it_stops_is_shown(tmp_path: Path) -> None:
    async def progress(_fraction: float, _message: str) -> None:
        return None

    client = _qwen_client(tmp_path)
    with pytest.raises(ModelError, match="needs at least 48 GB"):
        await client.generate_keyframe(_qwen_request(tmp_path, "Set_Day", "fail.png"), progress)


# --- The keyframe service on another machine: files travel over HTTP -------------------


async def test_the_frame_is_sent_and_the_keyframe_fetched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools = Path(__file__).resolve().parents[2] / "tools" / "tracelift"
    monkeypatch.syspath_prepend(str(tools))
    import run_keyframe
    import serve

    loaded: list[str] = []

    def load_pipeline(lora: str, _models: str, *, say: Any, **_: Any) -> str:
        loaded.append(Path(lora).name)
        return "pipe"

    def generate(_pipe: str, source: str, out: str, *, say: Any, **_: Any) -> str:
        say("STEP", 1, 2)
        Path(out).write_bytes(b"keyframe of " + Path(source).read_bytes())
        return out

    monkeypatch.setattr(run_keyframe, "load_pipeline", load_pipeline)
    monkeypatch.setattr(run_keyframe, "generate", generate)
    (tmp_path / "loras").mkdir()
    (tmp_path / "loras.json").write_text(json.dumps({"Set_Day": "day.safetensors"}))
    service = serve.Service(str(tmp_path), str(tmp_path / "base"), str(tmp_path / "work"), "k")
    server = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.handler(service))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"
    (tmp_path / "lumen.png").write_bytes(b"lumen")
    request = _qwen_request(tmp_path, "Set_Day")
    try:
        client = TraceLiftHttpClient(url, "k", poll_seconds=0.01, transfer_dir=tmp_path / "got")
        keyframe = await client.generate_keyframe(request, Progress())
        assert Path(keyframe.path).parent == tmp_path / "got"
        assert Path(keyframe.path).read_bytes() == b"keyframe of lumen"
        assert keyframe.frame_index == 62
        # The service says how long the model itself worked on the keyframe.
        assert keyframe.generation_seconds is not None and keyframe.generation_seconds >= 0

        # The model stays loaded for the next shot of the same scene.
        await client.generate_keyframe(request, Progress())
        assert loaded == ["day.safetensors"]

        other = request.model_copy(update={"set_name": "Set_Other"})
        with pytest.raises(ModelError, match="No LoRA is listed"):
            await client.generate_keyframe(other, Progress())
        wrong_key = TraceLiftHttpClient(url, "x", transfer_dir=tmp_path / "got")
        with pytest.raises(ModelError, match="HTTP 401"):
            await wrong_key.generate_keyframe(request, Progress())
    finally:
        server.shutdown()


# --- The propagation service on the GPU machine: same disk, paths in and out ------------


def _ripple_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, Any, list]:
    """The service from tools/ripple with a stand-in for the model."""
    tools = Path(__file__).resolve().parents[2] / "tools" / "ripple"
    monkeypatch.syspath_prepend(str(tools))
    import run_propagation

    spec = importlib.util.spec_from_file_location("ripple_serve", tools / "serve.py")
    assert spec is not None and spec.loader is not None
    serve = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(serve)
    asked: list[dict[str, Any]] = []

    def load_pipeline(_models: str, _lora: str, *, say: Any, **_: Any) -> str:
        return "pipe"

    def propagate(_pipe: str, video: str, keyframe: str, out: str, *, say: Any, **options: Any):
        say("STEP", 4, 8)
        asked.append({"video": video, "keyframe": keyframe, **options})
        width, height = options["out_size"]
        subprocess.run(
            ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
             f"testsrc=size={width}x{height}:rate=25", "-frames:v", "5",
             "-c:v", "prores_ks", "-pix_fmt", "yuv422p10le", out],
            check=True,
        )  # fmt: skip
        return {"path": out, "frame_count": 5, "seconds": 1.5}

    monkeypatch.setattr(run_propagation, "load_pipeline", load_pipeline)
    monkeypatch.setattr(run_propagation, "propagate", propagate)
    service = serve.Service("ripple.safetensors", str(tmp_path / "base"), str(tmp_path / "w"), "")
    service.turn.lock_file = str(tmp_path / "turn")
    server = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.handler(service))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return service, server, asked


async def test_the_propagation_service_makes_the_video_the_shot_needs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg is needed to write the stand-in's video")
    service, server, asked = _ripple_service(tmp_path, monkeypatch)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    (tmp_path / "key.png").write_bytes(b"k")
    (tmp_path / "lumen.mov").write_bytes(b"v")
    request = propagation_request().model_copy(
        update={
            "keyframe": Keyframe(
                path=str(tmp_path / "key.png"), frame_index=3, source=KeyframeSource.IMAGE_LORA
            ),
            "background_video": str(tmp_path / "lumen.mov"),
            "resolution": Resolution(width=320, height=180),
            "colourspace": "Untagged",
        }
    )
    try:
        model = RembrandHttpModelClient(url, "", poll_seconds=0.01)
        progress = Progress()
        output = await model.propagate(request, progress)
        # The file is on this disk, so it is measured, not taken on trust.
        assert Path(output.path).is_file() and Path(output.path).parent == tmp_path / "w"
        assert (output.frame_count, str(output.resolution)) == (5, "320x180")
        assert output.generation_seconds == 1.5  # the model's own time, as the service gave it
        assert asked == [
            {
                "video": str(tmp_path / "lumen.mov"),
                "keyframe": str(tmp_path / "key.png"),
                "keyframe_frame": 3,
                "out_size": (320, 180),
                "tagged": False,
            }
        ]
        assert any("Step 4 of 8" in message for _fraction, message in progress.seen)

        # Another model service takes the GPU: this one parks its model in memory (kept,
        # not dropped), and the next shot moves it back instead of loading it again.
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
        from gpu_turn import GpuTurn

        assert service.pipe == "pipe" and not service.parked
        with GpuTurn("keyframe", [url], str(tmp_path / "turn")).taken():
            assert service.pipe == "pipe" and service.parked
        await model.propagate(request, Progress())
        assert service.pipe == "pipe" and not service.parked

        missing = request.model_copy(update={"background_video": str(tmp_path / "none.mov")})
        with pytest.raises(ModelError, match="not on this machine"):
            await model.propagate(missing, Progress())
    finally:
        server.shutdown()
