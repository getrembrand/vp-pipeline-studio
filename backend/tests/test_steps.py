"""Step by step: the keyframe, then a person's decision, then the rest."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.conftest import MARKED_CLIP
from tests.test_package import make_shot
from vp_studio.config import Settings
from vp_studio.container import Container, build_container
from vp_studio.domain.enums import (
    Attention,
    ClipStatus,
    JobStatus,
    KeyframeSource,
    StageKey,
    StageStatus,
)
from vp_studio.domain.errors import InvalidStateError
from vp_studio.domain.models import Job, JobOptions
from vp_studio.main import create_app

pytestmark = pytest.mark.anyio


@pytest.fixture
def settings(settings: Settings) -> Settings:
    return settings.model_copy(update={"step_by_step": True})


@pytest.fixture
def container(settings: Settings) -> Container:
    return build_container(settings)


async def send(container: Container, clip_id: str = MARKED_CLIP, **options: object) -> Job:
    (job,) = await container.jobs.submit([clip_id], JobOptions(**options))
    await container.jobs.wait_until_idle()
    return job


def statuses(job: Job) -> dict[StageKey, StageStatus]:
    return {stage.key: stage.status for stage in job.stages}


async def test_a_job_stops_once_its_keyframe_is_made(container: Container) -> None:
    job = await send(container)

    assert job.status is JobStatus.KEYFRAME_REVIEW
    assert statuses(job)[StageKey.KEYFRAME] is StageStatus.PASSED
    assert statuses(job)[StageKey.PROPAGATE] is StageStatus.PENDING
    assert job.keyframe is not None and job.keyframe.source is KeyframeSource.IMAGE_LORA
    container.attention.refresh()
    assert job.attention is Attention.CREATIVE_DECISION
    clip = (await container.timeline.get()).find_clip(MARKED_CLIP)
    assert clip.status is ClipStatus.PROCESSING and "Keyframe ready" in (clip.note or "")
    assert not (await container.timeline.get()).results  # nothing is on V2 yet


async def test_a_good_keyframe_is_propagated_to_v2(container: Container) -> None:
    job = await send(container)
    await container.jobs.propagate(job.id)
    await container.jobs.wait_until_idle()

    assert job.status is JobStatus.AWAITING_REVIEW and job.delivered
    assert statuses(job)[StageKey.RELIGHT_FOREGROUND] is StageStatus.SKIPPED
    with pytest.raises(InvalidStateError, match="not waiting for a decision"):
        await container.jobs.propagate(job.id)


async def test_a_keyframe_can_be_replaced_with_your_own_still(
    container: Container, tmp_path: Path
) -> None:
    make_shot(tmp_path, "A_0001", keyframe=False)
    await container.package.load(str(tmp_path))
    job = await send(container, "clip_01")
    assert job.status is JobStatus.KEYFRAME_REVIEW

    async def upload() -> AsyncIterator[bytes]:
        yield b"my own still"

    # The shot is busy, so the ordinary import refuses; the waiting job's own does not.
    with pytest.raises(InvalidStateError, match="being processed"):
        await container.timeline.import_keyframe("clip_01", "mine.png", upload(), None)
    await container.timeline.import_keyframe(
        "clip_01", "mine.png", upload(), None, default_frame=40, while_waiting=True
    )
    await container.jobs.use_own_keyframe(job.id)

    assert job.status is JobStatus.KEYFRAME_REVIEW  # still waiting, now showing the still
    assert job.options.keyframe_source is KeyframeSource.PATH_TRACED
    assert job.keyframe is not None
    assert (Path(job.keyframe.path).name, job.keyframe.frame_index) == ("mine.png", 40)
    assert "Replaced with your own path-traced still (frame 40, 0 to 99)" in [
        line.message for line in job.logs
    ]

    await container.jobs.propagate(job.id)
    await container.jobs.wait_until_idle()
    assert job.delivered
    details = {item.label: item.value for item in job.stage(StageKey.PROPAGATE).details}
    assert details["Keyframe"] == "mine.png, frame 40"


async def test_the_foreground_is_relit_only_when_asked_after_the_result(
    container: Container,
) -> None:
    job = await send(container)
    with pytest.raises(InvalidStateError, match="while a result is waiting for review"):
        await container.jobs.relight_foreground(job.id)

    await container.jobs.propagate(job.id)
    await container.jobs.wait_until_idle()
    first_output = job.output

    await container.jobs.relight_foreground(job.id)
    await container.jobs.wait_until_idle()

    assert job.status is JobStatus.AWAITING_REVIEW and job.options.relight_foreground
    assert statuses(job)[StageKey.RELIGHT_FOREGROUND] is StageStatus.PASSED
    assert statuses(job)[StageKey.DELIVER] is StageStatus.PASSED
    assert job.output == first_output  # the same file name, composited again
    (result,) = (await container.timeline.get()).results
    assert result.job_id == job.id
    with pytest.raises(InvalidStateError, match="already relit"):
        await container.jobs.relight_foreground(job.id)


async def test_a_waiting_job_can_be_cancelled(container: Container) -> None:
    job = await send(container)
    await container.jobs.cancel(job.id)

    assert job.status is JobStatus.CANCELLED
    assert statuses(job)[StageKey.PROPAGATE] is StageStatus.SKIPPED
    assert (await container.timeline.get()).find_clip(MARKED_CLIP).status is ClipStatus.MARKED


def test_the_steps_over_http(settings: Settings, tmp_path: Path) -> None:
    make_shot(tmp_path, "A_0001")
    with TestClient(create_app(settings)) as client:
        assert client.get("/api/system").json()["step_by_step"] is True
        client.post("/api/package/load", json={"path": str(tmp_path)}).raise_for_status()
        # The folder's still shows frame 50: it stands in when that frame is the keyframe.
        frame = "/api/timeline/clips/clip_01/keyframe-frame"
        client.patch(frame, json={"frame_index": 50}).raise_for_status()
        (job,) = client.post("/api/jobs", json={"clip_ids": ["clip_01"]}).json()
        url = f"/api/jobs/{job['id']}"

        def wait_for(status: str) -> dict[str, object]:
            for _ in range(200):
                body = client.get(url).json()
                if body["status"] == status:
                    return body
            raise AssertionError(f"never reached {status}: {body['status']}")

        waiting = wait_for("keyframe_review")
        assert waiting["keyframe"]["path"].endswith("_pathtrace.exr")
        assert waiting["keyframe_url"] is None  # a browser cannot show an EXR

        replaced = client.put(
            f"{url}/keyframe", params={"filename": "mine.png"}, content=b"picture"
        ).json()
        assert replaced["status"] == "keyframe_review"
        assert replaced["keyframe"]["frame_index"] == waiting["keyframe"]["frame_index"]
        assert replaced["keyframe_url"].startswith(f"{url}/keyframe/file")
        assert client.get(replaced["keyframe_url"]).content == b"picture"

        assert client.post(f"{url}/propagate").status_code == 200
        wait_for("awaiting_review")
        assert client.post(f"{url}/relight-foreground").status_code == 200
        for _ in range(200):
            done = wait_for("awaiting_review")
            if done["options"]["relight_foreground"]:
                break
        stages = {stage["key"]: stage["status"] for stage in done["stages"]}
        assert stages["relight_foreground"] == "passed"
