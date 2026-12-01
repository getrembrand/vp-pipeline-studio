"""What a pipeline stage is, and the context stages share while a job runs."""

from dataclasses import dataclass
from typing import Protocol, TypeVar

from vp_studio.domain.enums import StageKey
from vp_studio.domain.errors import StageFailure
from vp_studio.domain.models import (
    Clip,
    Job,
    JobOptions,
    Keyframe,
    LayerSet,
    OutputSpec,
    RenderSet,
    StageDetail,
)
from vp_studio.ports.progress import ProgressCallback

T = TypeVar("T")


@dataclass
class StageContext:
    """Mutable state for one job run. Each stage reads what earlier stages produced."""

    job: Job
    clip: Clip
    fps: int
    report: ProgressCallback
    layers: LayerSet | None = None
    renders: RenderSet | None = None
    keyframe: Keyframe | None = None
    background: OutputSpec | None = None
    foreground_relit: bool = False

    def show(self, key: StageKey, items: list[tuple[str, str]]) -> None:
        """Record what a stage worked with, to be shown under it in the job view."""
        self.job.stage(key).details = [StageDetail(label=a, value=b) for a, b in items]

    @staticmethod
    def require(value: T | None, name: str) -> T:
        """Return ``value`` or fail the stage with a clear message if it is missing."""
        if value is None:
            raise StageFailure(f"Cannot continue: '{name}' was not produced by an earlier stage.")
        return value


def look_text(options: JobOptions) -> str:
    if options.lighting.value == "keep":
        return "Keep the lighting as shot"
    when = (options.time_of_day.value if options.time_of_day else "").replace("_", " ")
    return f"Change to {when}"


def name(path: str) -> str:
    """The file name of a path, for showing in a list."""
    return path.replace("\\", "/").rsplit("/", 1)[-1] or path


class Stage(Protocol):
    key: StageKey

    async def run(self, ctx: StageContext) -> None:
        """Do the stage's work. Raise ``StageFailure`` to stop the job."""
        ...
