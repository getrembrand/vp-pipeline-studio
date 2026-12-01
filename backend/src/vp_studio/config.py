"""Application settings, read from environment variables prefixed with ``VPS_``."""

from enum import Enum
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class ModelBackend(str, Enum):
    SIMULATED = "simulated"
    REMBRAND = "rembrand"


class ResolveBackend(str, Enum):
    SIMULATED = "simulated"
    SCRIPTING = "scripting"  # a running DaVinci Resolve, through its scripting API


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="VPS_", env_file=".env", extra="ignore")

    app_name: str = "VP Pipeline Studio"
    model_backend: ModelBackend = ModelBackend.SIMULATED
    resolve_backend: ResolveBackend = ResolveBackend.SIMULATED
    rembrand_api_url: str = ""
    rembrand_api_key: str = ""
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
    # A sample shot folder to try the importer with (built by tools/build_sample_package.py).
    sample_package_dir: Path = Path(__file__).resolve().parents[3] / "samples" / "demo_package"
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
