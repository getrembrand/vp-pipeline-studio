"""In-memory stand-in for a DaVinci Resolve project, loaded from a seed file."""

from collections.abc import Mapping
from importlib import resources

from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import ClipStatus, StageKey
from vp_studio.domain.errors import NotFoundError
from vp_studio.domain.models import Clip, LayerSet, OutputSpec, ResultClip, Timeline

_SEED_FILE = "timeline.json"


def _load_seed() -> Timeline:
    raw = resources.files("vp_studio.seed").joinpath(_SEED_FILE).read_text(encoding="utf-8")
    return Timeline.model_validate_json(raw)


class SimulatedResolveGateway:
    description = "In-memory timeline from a seed file"
    simulated = True

    def __init__(self, clock: SimulationClock) -> None:
        self._clock = clock
        self._timeline = _load_seed()

    async def get_timeline(self) -> Timeline:
        return self._timeline

    async def get_clip(self, clip_id: str) -> Clip:
        clip = self._timeline.find_clip(clip_id)
        if clip is None:
            raise NotFoundError(f"Clip '{clip_id}' is not on the timeline.")
        return clip

    async def set_clip_status(
        self, clip_id: str, status: ClipStatus, note: str | None = None
    ) -> Clip:
        clip = await self.get_clip(clip_id)
        clip.status = status
        clip.note = note
        return clip

    async def locate_layers(self, clip: Clip) -> LayerSet:
        await self._clock.pause(StageKey.LOCATE_LAYERS)
        return LayerSet(
            raw_plate=clip.source_path,
            matte=clip.matte,
            unreal_take=clip.unreal_take,
            camera_track=clip.camera_track,
        )

    async def place_result(
        self, clip: Clip, output: OutputSpec, job_id: str, version: int
    ) -> ResultClip:
        await self._clock.pause(StageKey.DELIVER)
        result = ResultClip(
            clip_id=clip.id,
            job_id=job_id,
            version=version,
            start_frame=output.start_frame,
            frame_count=output.frame_count,
            path=output.path,
        )
        self._timeline.remove_result(clip.id)  # a newer version replaces the older one
        self._timeline.results.append(result)
        return result

    async def set_clip_inputs(self, clip_id: str, changes: Mapping[str, object]) -> Clip:
        clip = await self.get_clip(clip_id)
        for field, value in changes.items():
            setattr(clip, field, value)
        return clip

    async def load_timeline(self, timeline: Timeline) -> Timeline:
        self._timeline = timeline
        return self._timeline

    async def remove_result(self, clip_id: str) -> None:
        self._timeline.remove_result(clip_id)

    async def reset(self) -> Timeline:
        self._timeline = _load_seed()
        return self._timeline
