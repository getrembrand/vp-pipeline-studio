"""Composition root: the one place where concrete adapters are chosen and wired."""

from dataclasses import dataclass
from pathlib import Path

from vp_studio.adapters.events.memory_bus import InMemoryEventBus
from vp_studio.adapters.model.qwen_lora import QwenLoraKeyframeClient
from vp_studio.adapters.model.rembrand_http import RembrandHttpModelClient
from vp_studio.adapters.model.simulated import SimulatedModelClient
from vp_studio.adapters.model.simulated_keyframe import SimulatedTraceLift
from vp_studio.adapters.model.tracelift_http import TraceLiftHttpClient
from vp_studio.adapters.package.frame_pictures import FramePictures
from vp_studio.adapters.package.proxies import ProxyBuilder
from vp_studio.adapters.persistence.memory import InMemoryJobRepository
from vp_studio.adapters.persistence.memory_pairs import InMemoryTrainingPairRepository
from vp_studio.adapters.quality.reported import ReportedQualityScorer
from vp_studio.adapters.quality.simulated import SimulatedQualityScorer
from vp_studio.adapters.render.simulated import SimulatedRenderGateway
from vp_studio.adapters.resolve.simulated import SimulatedResolveGateway
from vp_studio.adapters.simulation import SimulationClock
from vp_studio.config import KeyframeBackend, ModelBackend, ResolveBackend, Settings
from vp_studio.ports.event_bus import EventBus
from vp_studio.ports.model_client import KeyframeModelClient, RelightModelClient
from vp_studio.ports.resolve_gateway import ResolveGateway
from vp_studio.services.attention import AttentionMonitor, AttentionPolicy
from vp_studio.services.dataset_service import DatasetService
from vp_studio.services.job_service import JobService
from vp_studio.services.keyframe_store import KeyframeStore
from vp_studio.services.metrics_service import MetricsService
from vp_studio.services.notifier import Notifier
from vp_studio.services.package_service import PackageService
from vp_studio.services.pipeline_runner import PipelineRunner
from vp_studio.services.result_previews import ResultPreviews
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
    keyframe_model: KeyframeModelClient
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
    proxies = ProxyBuilder(
        settings.proxy_dir,
        stand_in_results=settings.model_backend is ModelBackend.SIMULATED,
    )

    resolve = _build_resolve_gateway(settings, clock)
    render = SimulatedRenderGateway(clock)
    model = _build_model_client(settings, clock)
    keyframe_model = _build_keyframe_model(settings, clock)

    def announce_workers() -> None:
        notifier.workers_updated(workers.all())

    workers = WorkerPool(settings.worker_count, on_change=announce_workers)

    # Order matters: this is the pipeline, top to bottom.
    stages = (
        IngestStage(resolve),
        LocateLayersStage(resolve),
        RenderLumenStage(render),
        KeyframeStage(render, keyframe_model),
        PropagateStage(model, ResultPreviews(resolve, proxies, notifier)),
        QcStage(),
        RelightForegroundStage(model),
        RecompositeStage(render),
        ScoreStage(ReportedQualityScorer(SimulatedQualityScorer(clock))),
        DeliverStage(resolve),
    )
    runner = PipelineRunner(
        stages, job_repository, resolve, workers, notifier, step_by_step=settings.step_by_step
    )

    jobs = JobService(job_repository, resolve, runner, notifier)

    return Container(
        settings=settings,
        events=events,
        model=model,
        keyframe_model=keyframe_model,
        resolve=resolve,
        workers=workers,
        timeline=TimelineService(
            resolve,
            notifier,
            KeyframeStore(settings.upload_dir),
            FramePictures(settings.proxy_dir / "frames"),
        ),
        jobs=jobs,
        package=PackageService(
            resolve,
            jobs,
            notifier,
            settings.sample_package_dir,
            settings.import_root,
            proxies,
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
        return RembrandHttpModelClient(
            settings.rembrand_api_url,
            settings.rembrand_api_key,
            poll_seconds=settings.model_poll_seconds,
            timeout_seconds=settings.model_timeout_seconds,
        )
    return SimulatedModelClient(clock)


# The single-frame version of the model team's inference script.
_TRACELIFT_RUNNER = Path(__file__).resolve().parents[3] / "tools" / "tracelift" / "run_keyframe.py"


def _build_keyframe_model(settings: Settings, clock: SimulationClock) -> KeyframeModelClient:
    if settings.keyframe_backend is KeyframeBackend.TRACELIFT:
        return TraceLiftHttpClient(
            settings.tracelift_api_url,
            settings.tracelift_api_key,
            poll_seconds=settings.model_poll_seconds,
            timeout_seconds=settings.model_timeout_seconds,
            transfer_dir=settings.keyframe_dir if settings.tracelift_transfer_files else None,
        )
    if settings.keyframe_backend is KeyframeBackend.QWEN_LORA:
        return QwenLoraKeyframeClient(
            python=settings.tracelift_python,
            runner=_TRACELIFT_RUNNER,
            lora_dir=settings.tracelift_lora_dir,
            base_model_dir=settings.tracelift_base_model_dir,
            output_dir=settings.keyframe_dir,
            timeout_seconds=settings.model_timeout_seconds,
        )
    return SimulatedTraceLift(clock)
