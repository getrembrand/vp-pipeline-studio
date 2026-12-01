"""Stand-in for a quality metric. The numbers are invented and say nothing about the model."""

from zlib import crc32

from vp_studio.adapters.simulation import SimulationClock
from vp_studio.domain.enums import FaultInjection, KeyframeSource, StageKey
from vp_studio.domain.models import Clip, OutputSpec, QualityScore

_METRIC = "Simulated distance to manual comp"
_POOR_SCORE = 0.24


class SimulatedQualityScorer:
    def __init__(self, clock: SimulationClock) -> None:
        self._clock = clock

    async def score(
        self,
        clip: Clip,
        output: OutputSpec,
        keyframe_source: KeyframeSource,
        debug_fault: FaultInjection,
    ) -> QualityScore:
        await self._clock.pause(StageKey.SCORE)
        if debug_fault is FaultInjection.POOR_QUALITY:
            value = _POOR_SCORE
        else:
            # Stable per shot, between 0.060 and 0.110.
            value = 0.060 + (crc32(clip.name.encode()) % 51) / 1000
        return QualityScore(
            metric=_METRIC,
            value=round(value, 3),
            reference=output.path.replace("_comp.mov", "_manual_comp.mov"),
        )
