"""HTTP-level tests: routing, status codes and error mapping."""

import asyncio
import time

import pytest
from fastapi.testclient import TestClient

from tests.conftest import MARKED_CLIP, UNTOUCHED_CLIP
from vp_studio.ports.event_bus import Event, EventType


def wait_for_status(client: TestClient, job_id: str, expected: str, timeout: float = 5.0) -> dict:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] == expected:
            return job
        time.sleep(0.02)
    raise AssertionError(f"Job never reached '{expected}', last status: {job['status']}")


def test_health_and_system(client: TestClient) -> None:
    assert client.get("/api/health").json() == {"status": "ok"}
    info = client.get("/api/system").json()
    assert [item["name"] for item in info["integrations"]] == [
        "DaVinci Resolve",
        "Unreal Engine",
        "TraceLift",
        "LTX Ripple video model",
        "Quality metric",
    ]
    assert all(item["simulated"] for item in info["integrations"])


def test_pipeline_has_ten_stages(client: TestClient) -> None:
    stages = client.get("/api/pipeline/stages").json()
    assert [stage["key"] for stage in stages] == [
        "ingest",
        "locate_layers",
        "render_lumen",
        "keyframe",
        "propagate",
        "qc",
        "relight_foreground",
        "recomposite",
        "score",
        "deliver",
    ]


def test_full_round_trip_over_http(client: TestClient) -> None:
    response = client.post("/api/jobs", json={"clip_ids": [MARKED_CLIP]})
    assert response.status_code == 201
    job_id = response.json()[0]["id"]

    wait_for_status(client, job_id, "awaiting_review")
    assert len(client.get("/api/timeline").json()["results"]) == 1

    review = client.post(f"/api/jobs/{job_id}/review", json={"decision": "approve"})
    assert review.status_code == 200 and review.json()["status"] == "approved"
    assert client.get("/api/metrics").json()["shots_approved"] == 1


def test_error_mapping(client: TestClient) -> None:
    assert client.get("/api/jobs/missing").status_code == 404
    assert client.post("/api/timeline/clips/missing/mark", json={"marked": True}).status_code == 404
    assert client.post("/api/jobs", json={"clip_ids": [UNTOUCHED_CLIP]}).status_code == 409
    assert client.post("/api/jobs", json={"clip_ids": []}).status_code == 422


def test_mark_then_reset(client: TestClient) -> None:
    marked = client.post(f"/api/timeline/clips/{UNTOUCHED_CLIP}/mark", json={"marked": True})
    assert marked.json()["status"] == "marked"
    assert client.post("/api/reset").status_code == 204
    clips = {clip["id"]: clip for clip in client.get("/api/timeline").json()["clips"]}
    assert clips[UNTOUCHED_CLIP]["status"] == "untouched"


def test_panel_toggles_are_validated_and_kept(client: TestClient) -> None:
    missing_time = {"clip_ids": [MARKED_CLIP], "lighting": "change"}
    assert client.post("/api/jobs", json=missing_time).status_code == 422

    body = {**missing_time, "time_of_day": "sunset", "relight_foreground": True}
    options = client.post("/api/jobs", json=body).json()[0]["options"]
    assert (options["lighting"], options["time_of_day"]) == ("change", "sunset")
    assert options["relight_foreground"] is True


def test_dataset_gate_over_http(client: TestClient) -> None:
    overview = client.get("/api/dataset").json()
    assert overview["accepted"] == 6 and overview["target"] == 100

    untuned = "/api/dataset/pairs/pair_03"
    assert client.post(f"{untuned}/submit").status_code == 409  # no ratio, materials unchecked
    client.patch(untuned, json={"ratio_stops": 3.2, "materials_checked": True})
    assert client.post(f"{untuned}/submit").json()["status"] == "awaiting_gate"
    assert client.post(f"{untuned}/review", json={"decision": "reject"}).status_code == 409
    accepted = client.post(f"{untuned}/review", json={"decision": "approve"}).json()
    assert accepted["status"] == "accepted"

    client.post("/api/reset")
    assert client.get("/api/dataset").json()["accepted"] == 6


@pytest.mark.anyio
async def test_the_heartbeat_is_sent_even_while_events_keep_coming() -> None:
    """A running job sends updates without a pause; the page must still hear the heartbeat."""
    from vp_studio.api.routes import events

    class Busy:
        def subscribe(self):  # an event every 10 ms, for ever
            async def flow():
                while True:
                    await asyncio.sleep(0.01)
                    yield Event(type=EventType.WORKERS_UPDATED, payload={})

            return flow()

    class Request:
        async def is_disconnected(self) -> bool:
            return False

    original = events._HEARTBEAT_SECONDS
    events._HEARTBEAT_SECONDS = 0.05
    try:
        stream = events._stream(Request(), Busy())  # type: ignore[arg-type]
        seen = [await anext(stream) for _ in range(40)]
        await stream.aclose()
    finally:
        events._HEARTBEAT_SECONDS = original
    beats = sum(1 for text in seen if text.startswith("event: ping"))
    assert beats >= 3  # the first one, and more among the 39 that follow
    assert beats < len(seen)  # the events themselves still come through
