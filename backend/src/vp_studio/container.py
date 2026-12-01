"""Composition root: the one place where concrete adapters are chosen and wired."""

from dataclasses import dataclass

from vp_studio.adapters.events.memory_bus import InMemoryEventBus
from vp_studio.adapters.model.rembrand_http import RembrandHttpModelClient
from vp_studio.adapters.model.simulated import SimulatedModelClient
from vp_studio.adapters.package.proxies import ProxyBuilder
from vp_studio.adapters.persistence.memory import InMemoryJobRepository
from vp_studio.adapters.persistence.memory_pairs import InMemoryTrainingPairRepository
from vp_studio.adapters.quality.reported import ReportedQualityScorer
from vp_studio.adapters.quality.simulated import SimulatedQualityScorer
from vp_studio.adapters.render.simulated import SimulatedRenderGateway
from vp_studio.adapters.resolve.simulated import SimulatedResolveGateway
from vp_studio.adapters.simulation import SimulationClock
from vp_studio.config import ModelBackend, ResolveBackend, Settings
from vp_studio.ports.event_bus import EventBus
from vp_studio.ports.model_client import RelightModelClient
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.attention import AttentionMonitor, AttentionPolicy
from vp_studio.services.dataset_service import DatasetService
from vp_studio.services.job_service import JobService
from vp_studio.services.keyframe_store import KeyframeStore
from vp_studio.services.metrics_service import MetricsService
from vp_studio.services.notifier import Notifier
from vp_studio.services.package_service import PackageService
from vp_studio.services.pipeline_runner import PipelineRunner
from vp_studio.services.stages.model_stages import (
    PropagateStage,
    QcStage,
    ScoreStage,
)
from vp_studio.services.stages.render_stages import (
    KeyframeStage,
    RecompositeStage,
    RelightForegroundStage,
    RenderLumenStage,
)
from vp_studio.services.stages.resolve_stages import DeliverStage, IngestStage, LocateLayersStage
from vp_studio.services.timeline_service import TimelineService
from vp_studio.services.worker_pool import WorkerPool


@dataclass(frozen=True)
class Container:
    settings: Settings
    events: EventBus
    model: RelightModelClient
    resolve: ResolveGateway
    workers: WorkerPool
    timeline: TimelineService
    jobs: JobService
    package: PackageService
    metrics: MetricsService
    dataset: DatasetService
    attention: AttentionMonitor


def build_container(settings: Settings) -> Container:
    clock = SimulationClock(settings.simulation_speed)
    events = InMemoryEventBus()
    job_repository = InMemoryJobRepository()
    attention_policy = AttentionPolicy(
        job_repository,
        stall_after_seconds=_real_seconds(settings.stall_after_seconds, settings),
        quality_threshold=settings.quality_outlier_threshold,
    )
    notifier = Notifier(events, annotate=attention_policy.apply)

    resolve = _build_resolve_gateway(settings, clock)
    render = SimulatedRenderGateway(clock)
    model = _build_model_client(settings, clock)

    def announce_workers() -> None:
        notifier.workers_updated(workers.all())

    workers = WorkerPool(settings.worker_count, on_change=announce_workers)

    # Order matters: this is the pipeline, top to bottom.
    stages = (
        IngestStage(resolve),
        LocateLayersStage(resolve),
        RenderLumenStage(render),
        KeyframeStage(render, model),
        PropagateStage(model),
        QcStage(),
        RelightForegroundStage(model),
        RecompositeStage(render),
        ScoreStage(ReportedQualityScorer(SimulatedQualityScorer(clock))),
        DeliverStage(resolve),
    )
    runner = PipelineRunner(stages, job_repository, resolve, workers, notifier)

    jobs = JobService(job_repository, resolve, runner, notifier)

    return Container(
        settings=settings,
        events=events,
        model=model,
        resolve=resolve,
        workers=workers,
        timeline=TimelineService(resolve, notifier, KeyframeStore(settings.upload_dir)),
        jobs=jobs,
        package=PackageService(
            resolve,
            jobs,
            notifier,
            settings.sample_package_dir,
            settings.import_root,
            ProxyBuilder(settings.proxy_dir),
        ),
        metrics=MetricsService(job_repository, resolve, workers, settings),
        dataset=DatasetService(InMemoryTrainingPairRepository(), settings.dataset_target_pairs),
        attention=AttentionMonitor(attention_policy, job_repository, notifier),
    )


def _real_seconds(nominal_seconds: float, settings: Settings) -> float:
    """Scale a duration given at simulation speed 1.0 to the configured speed."""
    speed = settings.simulation_speed
    return nominal_seconds / speed if speed > 0 else nominal_seconds


def _build_resolve_gateway(settings: Settings, clock: SimulationClock) -> ResolveGateway:
    if settings.resolve_backend is ResolveBackend.SCRIPTING:
        # Imported here so the simulator never needs Resolve's scripting module.
        from vp_studio.adapters.resolve.scripting import ResolveScriptingGateway, connect

        return ResolveScriptingGateway(connect())
    return SimulatedResolveGateway(clock)


def _build_model_client(settings: Settings, clock: SimulationClock) -> RelightModelClient:
    if settings.model_backend is ModelBackend.REMBRAND:
        return RembrandHttpModelClient(settings.rembrand_api_url, settings.rembrand_api_key)
    return SimulatedModelClient(clock)
