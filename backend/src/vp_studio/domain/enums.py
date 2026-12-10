"""Enumerations shared by the whole backend."""

from enum import Enum


class ClipStatus(str, Enum):
    """Where a timeline clip is in the round trip.

    The first two follow Whisper's convention (Orange = fix requested,
    Yellow = queued). The remaining colours are this application's own choice.
    """

    UNTOUCHED = "untouched"
    MARKED = "marked"  # Orange: producer asked for a fix
    QUEUED = "queued"  # Yellow: job accepted, waiting for a worker
    PROCESSING = "processing"  # Blue: a worker is on it
    IN_REVIEW = "in_review"  # Purple: result is on V2, waiting for a human
    APPROVED = "approved"  # Green
    REJECTED = "rejected"  # Pink: result removed from V2, can be resubmitted


SUBMITTABLE_CLIP_STATUSES = frozenset({ClipStatus.MARKED, ClipStatus.REJECTED})


class JobStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    # The keyframe is made and the job waits: propagate it, or replace it with your own.
    KEYFRAME_REVIEW = "keyframe_review"
    AWAITING_REVIEW = "awaiting_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    FAILED = "failed"
    CANCELLED = "cancelled"
    SUPERSEDED = "superseded"  # taken off V2 before review, when another version was restored


ACTIVE_JOB_STATUSES = frozenset({JobStatus.QUEUED, JobStatus.RUNNING})


class StageKey(str, Enum):
    INGEST = "ingest"
    LOCATE_LAYERS = "locate_layers"
    RENDER_LUMEN = "render_lumen"
    KEYFRAME = "keyframe"
    PROPAGATE = "propagate"
    QC = "qc"
    RELIGHT_FOREGROUND = "relight_foreground"
    RECOMPOSITE = "recomposite"
    SCORE = "score"
    DELIVER = "deliver"


class StageStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    SKIPPED = "skipped"


class KeyframeSource(str, Enum):
    """How the single reference frame is produced."""

    PATH_TRACED = "path_traced"  # Unreal path tracer, low samples + denoiser
    # TraceLift, the keyframe model, makes it from the Lumen frame. The value is the
    # model's working name and is kept because stored jobs and shot folders use it.
    IMAGE_LORA = "image_lora"


class FaultInjection(str, Enum):
    """Deliberate failures, so the error paths can be exercised from the UI."""

    NONE = "none"
    SHORT_OUTPUT = "short_output"  # model returns one frame too few -> QC must catch it
    MODEL_TIMEOUT = "model_timeout"  # model call fails midway
    STALL = "stall"  # model stops reporting progress -> dashboard must show "stalled"
    POOR_QUALITY = "poor_quality"  # result scores badly -> dashboard must show "outlier"
    WRONG_FORMAT = "wrong_format"  # model returns 8-bit H.264 in sRGB -> QC must catch it


class LightingMode(str, Enum):
    """Panel toggle from Whisper's flow: keep the shot's lighting, or change it."""

    KEEP = "keep"
    CHANGE = "change"


class TimeOfDay(str, Enum):
    MIDDAY = "midday"
    GOLDEN_HOUR = "golden_hour"
    SUNSET = "sunset"
    DUSK = "dusk"
    NIGHT = "night"


class Attention(str, Enum):
    """What the dashboard says about a job. The five states are Whisper's list."""

    NONE = "none"  # finished, nothing to do
    IN_PROGRESS = "in_progress"
    STALLED = "stalled"
    CREATIVE_DECISION = "creative_decision"  # a human must approve or send back
    TECHNICAL_DECISION = "technical_decision"  # delivery checks failed: retry or drop
    BROKEN = "broken"  # the job failed for another reason
    OUTLIER = "outlier"  # delivered, but far from the other shots


class ReviewDecision(str, Enum):
    APPROVE = "approve"
    REJECT = "reject"


class Evidence(str, Enum):
    """How well-established a pipeline step is, according to the project documents."""

    FACT = "fact"  # works today / measured independently of the proposal
    REPORTED = "reported"  # measured and reported by Rembrand, not yet verified by Whisper
    PROPOSAL = "proposal"  # Rembrand's proposed method
    PLAN = "plan"  # planned integration, not built


class System(str, Enum):
    RESOLVE = "DaVinci Resolve"
    UNREAL = "Unreal Engine"
    MODEL = "Rembrand model"
    PIPELINE = "Pipeline"


class PairStatus(str, Enum):
    """Where a Lumen/Pathtrace training pair is on its way into the dataset."""

    NEEDS_TUNING = "needs_tuning"
    AWAITING_GATE = "awaiting_gate"
    ACCEPTED = "accepted"
    REJECTED = "rejected"


class CloudCover(str, Enum):
    CLEAR = "clear"
    PARTLY_CLOUDY = "partly_cloudy"
    OVERCAST = "overcast"


class Atmosphere(str, Enum):
    CLEAR = "clear"
    HAZY = "hazy"


class FootageSource(str, Enum):
    """Where the Lumen background came from. Names as used in Whisper's document."""

    FTV = "ftv"
    MBI = "mbi"
    TEST_SHOOT = "test_shoot"


class TimelineSource(str, Enum):
    """Where the shots on the timeline came from."""

    SEED = "seed"  # the demo timeline shipped with the app
    PACKAGE = "package"  # a shot folder on disk, read by the importer
    RESOLVE = "resolve"  # a running DaVinci Resolve


class InputStatus(str, Enum):
    """Result of one pre-flight check on a shot's inputs."""

    OK = "ok"
    MISSING = "missing"
    OPTIONAL = "optional"  # not there, and only needed for one of the choices
    ASSUMED = "assumed"  # demo data: named, but nothing on disk to check


class WorkerStatus(str, Enum):
    IDLE = "idle"
    BUSY = "busy"
