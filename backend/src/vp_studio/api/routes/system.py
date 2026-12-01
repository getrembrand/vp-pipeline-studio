"""Health, build information, static pipeline description and the demo reset."""

from fastapi import APIRouter, status

from vp_studio import __version__
from vp_studio.adapters.model.simulated import SimulatedModelClient
from vp_studio.api.deps import (
    ContainerDep,
    DatasetServiceDep,
    JobServiceDep,
    MetricsServiceDep,
    TimelineServiceDep,
    WorkerPoolDep,
)
from vp_studio.api.schemas import Integration, SystemInfo
from vp_studio.domain.models import Worker
from vp_studio.domain.pipeline import PIPELINE, StageDefinition
from vp_studio.services.metrics_service import Metrics

router = APIRouter(tags=["system"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/system", response_model=SystemInfo)
async def system_info(container: ContainerDep) -> SystemInfo:
    model = container.model
    return SystemInfo(
        app_name=container.settings.app_name,
        version=__version__,
        simulation_speed=container.settings.simulation_speed,
        integrations=[
            Integration(
                name="DaVinci Resolve",
                role="Timeline, clip colours, placing results on V2",
                adapter=container.resolve.description,
                simulated=container.resolve.simulated,
            ),
            Integration(
                name="Unreal Engine",
                role="Lumen, depth and normal renders; path-traced keyframe",
                adapter="Timed stand-in, writes no files",
                simulated=True,
            ),
            Integration(
                name="Rembrand model",
                role="Keyframe, look propagation, optional foreground relight",
                adapter=model.name,
                simulated=isinstance(model, SimulatedModelClient),
            ),
            Integration(
                name="Quality metric",
                role="Scores each composite against a reference of the same shot",
                adapter="Figures reported in Rembrand's 12-clip deck; invented where none exist",
                simulated=True,
            ),
        ],
    )


@router.get("/pipeline/stages", response_model=list[StageDefinition])
async def pipeline_stages() -> list[StageDefinition]:
    return list(PIPELINE)


@router.get("/workers", response_model=list[Worker])
async def list_workers(workers: WorkerPoolDep) -> list[Worker]:
    return workers.all()


@router.get("/metrics", response_model=Metrics)
async def metrics(service: MetricsServiceDep) -> Metrics:
    return await service.summary()


@router.post("/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_demo(
    jobs: JobServiceDep, dataset: DatasetServiceDep, timeline: TimelineServiceDep
) -> None:
    dataset.reset()
    timeline.clear_uploads()
    await jobs.reset()
