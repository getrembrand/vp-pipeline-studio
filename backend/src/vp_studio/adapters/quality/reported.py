"""Quality scores that a project document already reports for a shot.

Nothing is measured here. For the Rumah Bekasi shots, Rembrand's 12-clip comparison gives
an LPIPS figure per method; this adapter hands that figure back so the dashboard shows a
real number. Shots without a reported figure fall through to the wrapped scorer.
"""

from vp_studio.domain.enums import FaultInjection, KeyframeSource
from vp_studio.domain.models import Clip, OutputSpec, QualityScore
from vp_studio.ports.quality_scorer import QualityScorer


class ReportedQualityScorer:
    def __init__(self, fallback: QualityScorer) -> None:
        self._fallback = fallback

    async def score(
        self,
        clip: Clip,
        output: OutputSpec,
        keyframe_source: KeyframeSource,
        debug_fault: FaultInjection,
    ) -> QualityScore:
        fallback = await self._fallback.score(clip, output, keyframe_source, debug_fault)
        reported = clip.reported_quality
        if reported is None or debug_fault is FaultInjection.POOR_QUALITY:
            return fallback
        return QualityScore(
            metric=f"{reported.metric} (reported in {reported.source})",
            value=reported.by_keyframe[keyframe_source],
            reference="Path-traced render of the same take",
            baseline=reported.lumen,
            simulated=False,
        )
