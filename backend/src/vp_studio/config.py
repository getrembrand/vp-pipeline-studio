"""Application settings, read from environment variables prefixed with ``VPS_``."""

from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[3]


class ModelBackend(str, Enum):
    SIMULATED = "simulated"
    REMBRAND = "rembrand"


class KeyframeBackend(str, Enum):
    SIMULATED = "simulated"
    TRACELIFT = "tracelift"  # the real TraceLift API, over HTTP
    QWEN_LORA = "qwen_lora"  # the per-scene LoRAs, run on this machine (48 GB GPU)


class ResolveBackend(str, Enum):
    SIMULATED = "simulated"
    SCRIPTING = "scripting"  # a running DaVinci Resolve, through its scripting API


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VPS_", env_file=".env", extra="ignore")

    app_name: str = "VP Pipeline Studio"
    # The video model (look propagation, foreground relight) and the keyframe model
    # (TraceLift) are switched on separately, so each can go live when it is ready.
    model_backend: ModelBackend = ModelBackend.SIMULATED
    keyframe_backend: KeyframeBackend = KeyframeBackend.SIMULATED
    resolve_backend: ResolveBackend = ResolveBackend.SIMULATED
    rembrand_api_url: str = ""
    rembrand_api_key: str = ""
    tracelift_api_url: str = ""
    tracelift_api_key: str = ""
    # For VPS_KEYFRAME_BACKEND=tracelift when the model is on another machine that shares
    # no storage with this one: the background frame is sent to it and the keyframe fetched.
    tracelift_transfer_files: bool = False
    # For VPS_KEYFRAME_BACKEND=qwen_lora. The Python of the model's own environment
    # (tools/tracelift/setup.sh makes it), the folder holding loras.json and loras/, and
    # the folder holding the base model Qwen/Qwen-Image-2.1 (33 GB, fetched on first use).
    tracelift_python: Path = _ROOT / "models" / "tracelift" / "env" / "bin" / "python"
    tracelift_lora_dir: Path = _ROOT / "models" / "tracelift"
    tracelift_base_model_dir: Path = Path.home() / "models"
    # Where generated keyframes are written.
    keyframe_dir: Path = _ROOT / "var" / "keyframes"
    # How often a running model job is asked for its progress, and when to give up on it.
    model_poll_seconds: float = Field(default=2.0, gt=0)
    model_timeout_seconds: float = Field(default=3600.0, gt=0)
    # A job stops once its keyframe is made and waits for a person to look at it. Set to
    # false to run every shot straight through to V2.
    step_by_step: bool = True
    worker_count: int = Field(default=2, ge=1, le=16)
    simulation_speed: float = Field(default=1.0, ge=0)
    # A running job with no progress for this long is shown as stalled (at speed 1.0).
    stall_after_seconds: float = Field(default=6.0, gt=0)
    # A delivered shot scoring worse than this against the manual comp is an outlier.
    quality_outlier_threshold: float = Field(default=0.15, gt=0)
    # Price of one GPU hour. Leave unset to show GPU time only, without a cost.
    gpu_hourly_rate_usd: float | None = Field(default=None, ge=0)
    # Accepted Lumen/Pathtrace pairs wanted before training.
    dataset_target_pairs: int = Field(default=100, ge=1)
    # The shot folder the "Try the sample folder" link opens: the proof-of-concept folder
    # (built by tools/poc/build_minimal_poc.py).
    sample_package_dir: Path = Path(__file__).resolve().parents[3] / "samples" / "POC_Bekasi"
    # If set, shot folders can only be opened from inside this folder.
    import_root: Path | None = None
    # Where files the user imports in the browser are kept (path-traced keyframes).
    upload_dir: Path = Path(__file__).resolve().parents[3] / "var" / "uploads"
    # Where web copies of a shot folder's videos are kept.
    proxy_dir: Path = Path(__file__).resolve().parents[3] / "var" / "proxies"
    cors_origins: list[str] = ["http://localhost:5173", "http://127.0.0.1:5173"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
