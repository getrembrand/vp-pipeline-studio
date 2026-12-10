"""Health, build information, static pipeline description and the reset."""

from fastapi import APIRouter, status

from vp_studio import __version__
from vp_studio.adapters.model.simulated import SimulatedModelClient
from vp_studio.adapters.model.simulated_keyframe import SimulatedTraceLift
from vp_studio.api.deps import (
    ContainerDep,
    DatasetServiceDep,
    JobServiceDep,
    MetricsServiceDep,
    PackageServiceDep,
    TimelineServiceDep,
    WorkerPoolDep,
)
from vp_studio.api.schemas import Integration, SystemInfo
from vp_studio.domain.models import Worker
from vp_studio.domain.pipeline import PIPELINE, StageDefinition
from vp_studio.ports.model_client import (
    KEYFRAME_MODEL_ENGINE,
    KEYFRAME_MODEL_NAME,
    PROPAGATION_MODEL_NAME,
)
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
        step_by_step=container.settings.step_by_step,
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
                name=KEYFRAME_MODEL_NAME,
                role=(
                    f"Keyframe generation on {KEYFRAME_MODEL_ENGINE}: one frame of the "
                    "original background in, one image out"
                ),
                adapter=container.keyframe_model.name,
                simulated=isinstance(container.keyframe_model, SimulatedTraceLift),
            ),
            Integration(
                name=f"{PROPAGATION_MODEL_NAME} video model",
                role=(
                    "Keyframe propagation: the keyframe and the original background video "
                    "in, the new background video out. Optional foreground relight"
                ),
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
async def reset_changes(
    jobs: JobServiceDep,
    dataset: DatasetServiceDep,
    timeline: TimelineServiceDep,
    package: PackageServiceDep,
) -> None:
    """Undo every change. With a shot folder open, the shots go back to how they were right
    after it was opened. With none open, the starting timeline comes back."""
    dataset.reset()
    timeline.clear_uploads()
    if not await package.reopen():
        await jobs.reset()
