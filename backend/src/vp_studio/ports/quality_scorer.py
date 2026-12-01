"""Port for scoring a delivered composite against a manual comp of the same shot.

Whisper's document lists this as a success criterion. The metric is not chosen yet.
"""

from typing import Protocol

from vp_studio.domain.enums import FaultInjection, KeyframeSource
from vp_studio.domain.models import Clip, OutputSpec, QualityScore


class QualityScorer(Protocol):
    async def score(
        self,
        clip: Clip,
        output: OutputSpec,
        keyframe_source: KeyframeSource,
        debug_fault: FaultInjection,
    ) -> QualityScore:
        """Return the score. ``debug_fault`` is a test hook; real adapters must ignore it."""
        ...
