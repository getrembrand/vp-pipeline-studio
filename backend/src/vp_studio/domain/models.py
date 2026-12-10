"""Domain entities. Plain data with a few small, state-free helpers."""

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field, computed_field, model_validator

from vp_studio.domain.enums import (
    Attention,
    ClipStatus,
    FaultInjection,
    InputStatus,
    JobStatus,
    KeyframeSource,
    LightingMode,
    ReviewDecision,
    StageKey,
    StageStatus,
    TimelineSource,
    TimeOfDay,
    WorkerStatus,
)


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


# --------------------------------------------------------------------------- timeline


class Resolution(BaseModel):
    width: int
    height: int

    def __str__(self) -> str:
        return f"{self.width}x{self.height}"


class ReportedQuality(BaseModel):
    """Scores a project document already gives for a shot. This app did not measure them."""

    metric: str
    source: str
    lumen: float  # the untreated Lumen render, as a baseline
    by_keyframe: dict[KeyframeSource, float]


class Clip(BaseModel):
    """A filmed shot on video track 1 of the edit."""

    id: str
    name: str
    set_name: str
    scene: str  # preview hint for the UI, e.g. "villa_day"
    camera: str
    start_frame: int  # absolute timeline frame, inclusive
    frame_count: int
    resolution: Resolution
    colourspace: str
    codec: str = "Apple ProRes 422 HQ"
    bit_depth: int = 10
    source_path: str
    unreal_take: str
    # Where the matte and the camera track are. None means: next to the plate, by naming rule.
    matte_path: str | None = None
    camera_track_path: str | None = None
    # True when the camera move was recorded inside the Unreal take itself (a stage take
    # with its own tracked camera), so there is no separate camera track file to find.
    camera_in_take: bool = False
    # A path-traced still of one frame, given by the user. The model spreads its look
    # over the shot. None means no keyframe was given: TraceLift then makes one.
    keyframe_path: str | None = None
    keyframe_frame: int = 0  # which frame of the shot it shows, counted from 0
    keyframe_url: str | None = None  # set when a browser can show the file
    # The stage screen colour behind the actors, "green" or "blue": how the plate is keyed.
    screen: str = "green"
    # The frame the user chose on the timeline for TraceLift to make the keyframe from,
    # counted from 0. None: frame 0.
    chosen_keyframe_frame: int | None = None
    # Simulation only: a real file the stand-in model hands back as its output.
    model_output_path: str | None = None
    # The original background at the keyframe's frame, as a still: what the keyframe
    # model is given. None when the folder has no such still.
    background_frame_path: str | None = None
    # The original background video the user gives for the shot (the Lumen render). Both
    # models are given it. The folder's depth and normals, when it has them, are not used.
    lumen_path: str | None = None
    # True for a shot read from real footage: a placeholder then never invents its output.
    real_footage: bool = False
    depth_path: str | None = None
    normals_path: str | None = None
    source_timecode: str | None = None  # the plate file's own start timecode
    status: ClipStatus = ClipStatus.UNTOUCHED
    note: str | None = None
    # Real frames of the shot taken from project documents, by view name -> URL.
    # Empty for shots that only have an illustrated preview.
    stills: dict[str, str] = Field(default_factory=dict)
    stills_source: str | None = None
    # Playable clips of the shot, by view name -> URL. Empty for shots without any.
    videos: dict[str, str] = Field(default_factory=dict)
    videos_source: str | None = None
    reported_quality: ReportedQuality | None = None

    @property
    def end_frame(self) -> int:
        """Absolute timeline frame, exclusive."""
        return self.start_frame + self.frame_count

    @computed_field  # type: ignore[prop-decorator]
    @property
    def generation_frame(self) -> int:
        """The frame TraceLift makes the keyframe from, counted from 0: the one chosen on
        the timeline, or else frame 0. Always inside the shot."""
        return min(max(self.chosen_keyframe_frame or 0, 0), max(self.frame_count - 1, 0))

    @property
    def matte(self) -> str:
        return self.matte_path or _beside(self.source_path, "_matte.mov")

    @property
    def camera_track(self) -> str:
        return self.camera_track_path or _beside(self.source_path, "_mosys.fbx")


def _beside(plate: str, suffix: str) -> str:
    """This app's naming rule for a file that belongs to a plate."""
    return f"{plate.rsplit('.', 1)[0]}{suffix}" if plate else ""


class ResultClip(BaseModel):
    """A processed version placed on video track 2, directly above its original."""

    clip_id: str
    job_id: str
    version: int
    start_frame: int
    frame_count: int
    path: str


class Timeline(BaseModel):
    id: str
    name: str
    fps: int
    clips: list[Clip]
    results: list[ResultClip] = Field(default_factory=list)
    source: TimelineSource = TimelineSource.SEED
    package_root: str | None = None  # the shot folder, when source is PACKAGE

    def find_clip(self, clip_id: str) -> Clip | None:
        return next((clip for clip in self.clips if clip.id == clip_id), None)

    def remove_result(self, clip_id: str) -> None:
        self.results = [result for result in self.results if result.clip_id != clip_id]


# -------------------------------------------------------------------------- pre-flight


KEYFRAME_CHECK = "keyframe"


class InputCheck(BaseModel):
    key: str
    label: str
    status: InputStatus
    detail: str


class ClipPreflight(BaseModel):
    """Whether a shot has everything the pipeline needs before it can be sent."""

    clip_id: str
    clip_name: str
    checks: list[InputCheck]

    @computed_field  # type: ignore[prop-decorator]
    @property
    def ready(self) -> bool:
        return all(check.status is not InputStatus.MISSING for check in self.checks)

    @property
    def missing(self) -> list[str]:
        return self.missing_for(KeyframeSource.IMAGE_LORA)

    def missing_for(self, keyframe_source: KeyframeSource) -> list[str]:
        """What stops the shot from being sent. The user's own path-traced still is only
        needed when it was chosen as the keyframe; otherwise TraceLift makes one."""
        own_still = keyframe_source is KeyframeSource.PATH_TRACED
        return [
            check.label
            for check in self.checks
            if check.status is InputStatus.MISSING
            or (own_still and check.key == KEYFRAME_CHECK and check.status is InputStatus.OPTIONAL)
        ]


class ClipInputs(BaseModel):
    """Corrections a user makes on the pre-flight screen. None leaves a value as it is."""

    unreal_take: str | None = None
    matte_path: str | None = None
    camera_track_path: str | None = None
    keyframe_path: str | None = None
    keyframe_frame: int | None = Field(default=None, ge=0)
    chosen_keyframe_frame: int | None = Field(default=None, ge=0)


# ------------------------------------------------------------------ pipeline artefacts


class LayerSet(BaseModel):
    """Everything the pipeline must find for one shot before it can start."""

    raw_plate: str
    matte: str
    unreal_take: str
    camera_track: str


class RenderSet(BaseModel):
    """Real-time renders of the background, from Unreal."""

    lumen: str
    depth: str
    normals: str
    frame_count: int


class Keyframe(BaseModel):
    path: str
    frame_index: int
    source: KeyframeSource
    # How long the keyframe model worked on it: the model's own figure when it gives one,
    # else the time the whole call took. None for a still the user gave.
    generation_seconds: float | None = None


class OutputSpec(BaseModel):
    """Technical description of a delivered clip. Checked against the original by QC."""

    path: str
    start_frame: int
    frame_count: int
    fps: int
    resolution: Resolution
    colourspace: str
    codec: str
    bit_depth: int
    # How long the model itself worked on the clip, when it says so. Not a delivery check.
    generation_seconds: float | None = None


# ------------------------------------------------------------------------------- jobs


class JobOptions(BaseModel):
    """What the producer chose in the panel before confirming."""

    keyframe_source: KeyframeSource = KeyframeSource.IMAGE_LORA
    lighting: LightingMode = LightingMode.KEEP
    time_of_day: TimeOfDay | None = None  # only when the lighting is changed
    # Optional stage: an AI model relights the foreground to match the new background.
    relight_foreground: bool = False
    fault: FaultInjection = FaultInjection.NONE

    @model_validator(mode="after")
    def _time_of_day_matches_lighting(self) -> "JobOptions":
        if self.lighting is LightingMode.CHANGE and self.time_of_day is None:
            raise ValueError("Choose a time of day when the lighting is changed.")
        if self.lighting is LightingMode.KEEP:
            self.time_of_day = None
        return self


class StageDetail(BaseModel):
    """One thing a stage worked with or made, shown under the stage in the job view."""

    label: str
    value: str


class StageRun(BaseModel):
    key: StageKey
    status: StageStatus = StageStatus.PENDING
    progress: float = 0.0
    message: str | None = None
    details: list[StageDetail] = Field(default_factory=list)
    started_at: datetime | None = None
    finished_at: datetime | None = None


class QcCheck(BaseModel):
    key: str
    label: str
    expected: str
    actual: str
    passed: bool


class QualityScore(BaseModel):
    """How close a delivered composite is to a manual comp of the same shot."""

    metric: str
    value: float  # lower is closer
    reference: str
    baseline: float | None = None  # the same metric for the untreated Lumen render
    simulated: bool = True  # False when the value comes from a project document


class LogLine(BaseModel):
    at: datetime = Field(default_factory=utc_now)
    stage: StageKey | None = None
    message: str


class Review(BaseModel):
    decision: ReviewDecision
    reviewer: str
    note: str | None = None
    at: datetime = Field(default_factory=utc_now)


class Job(BaseModel):
    id: str = Field(default_factory=lambda: new_id("job"))
    clip_id: str
    clip_name: str
    version: int
    options: JobOptions
    status: JobStatus = JobStatus.QUEUED
    stages: list[StageRun]
    worker_id: str | None = None
    qc_checks: list[QcCheck] = Field(default_factory=list)
    # The keyframe this job uses, once it is made, and a URL when a browser can show it.
    keyframe: Keyframe | None = None
    keyframe_url: str | None = None
    output: OutputSpec | None = None
    quality: QualityScore | None = None
    attention: Attention = Attention.IN_PROGRESS
    review: Review | None = None
    error: str | None = None
    logs: list[LogLine] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)
    started_at: datetime | None = None
    last_progress_at: datetime | None = None
    paused_at: datetime | None = None  # set while the job waits for a person
    finished_at: datetime | None = None

    def stage(self, key: StageKey) -> StageRun:
        return next(stage for stage in self.stages if stage.key == key)

    @computed_field  # type: ignore[prop-decorator]
    @property
    def delivered(self) -> bool:
        """True once this version was placed on V2. It can then be restored later."""
        return self.stage(StageKey.DELIVER).status is StageStatus.PASSED

    def log(self, message: str, stage: StageKey | None = None) -> None:
        self.logs.append(LogLine(stage=stage, message=message))


# ---------------------------------------------------------------------------- workers


class Worker(BaseModel):
    id: str
    name: str
    gpu: str
    status: WorkerStatus = WorkerStatus.IDLE
    job_id: str | None = None
