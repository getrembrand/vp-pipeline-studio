"""FastAPI dependencies. Routes ask for a service; they never build one."""

from typing import Annotated

from fastapi import Depends, Request

from vp_studio.container import Container
from vp_studio.services.dataset_service import DatasetService
from vp_studio.services.job_service import JobService
from vp_studio.services.metrics_service import MetricsService
from vp_studio.services.package_service import PackageService
from vp_studio.services.timeline_service import TimelineService
from vp_studio.services.worker_pool import WorkerPool


def get_container(request: Request) -> Container:
    return request.app.state.container


ContainerDep = Annotated[Container, Depends(get_container)]


def _timeline(container: ContainerDep) -> TimelineService:
    return container.timeline


def _jobs(container: ContainerDep) -> JobService:
    return container.jobs


def _metrics(container: ContainerDep) -> MetricsService:
    return container.metrics


def _dataset(container: ContainerDep) -> DatasetService:
    return container.dataset


def _package(container: ContainerDep) -> PackageService:
    return container.package


def _workers(container: ContainerDep) -> WorkerPool:
    return container.workers


TimelineServiceDep = Annotated[TimelineService, Depends(_timeline)]
JobServiceDep = Annotated[JobService, Depends(_jobs)]
MetricsServiceDep = Annotated[MetricsService, Depends(_metrics)]
DatasetServiceDep = Annotated[DatasetService, Depends(_dataset)]
WorkerPoolDep = Annotated[WorkerPool, Depends(_workers)]
PackageServiceDep = Annotated[PackageService, Depends(_package)]
