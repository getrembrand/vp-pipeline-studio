"""Shared fixtures. Everything runs with an instant simulation clock."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from vp_studio.config import Settings
from vp_studio.container import Container, build_container
from vp_studio.main import create_app

MARKED_CLIP = "clip_02"  # marked in the seed timeline
UNTOUCHED_CLIP = "clip_01"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


@pytest.fixture
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    uploads = tmp_path_factory.mktemp("uploads")
    return Settings(
        simulation_speed=0,
        step_by_step=False,  # most tests follow a shot straight through to V2
        worker_count=2,
        upload_dir=uploads,
        proxy_dir=uploads / "proxies",
        _env_file=None,
    )


@pytest.fixture
def container(settings: Settings) -> Container:
    return build_container(settings)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client
