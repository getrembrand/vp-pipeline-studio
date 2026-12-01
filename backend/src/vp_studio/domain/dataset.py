"""Training pairs: a real-time Lumen background and a Pathtrace render of the same frames.

Follows section 1 of Whisper's document (11 Nov 2026). A scene tuned for Lumen does not
look right when the renderer is simply switched, so each pair is re-tuned by hand: keep
the overall luminance and set the contrast ratio between skylight and directional light.
"""

from collections.abc import Iterable

from pydantic import BaseModel, Field, computed_field

from vp_studio.domain.enums import Atmosphere, CloudCover, FootageSource, PairStatus
from vp_studio.domain.models import Review

MAX_RATIO_STOPS = 6.0
_RELIABLE_MIN_PAIRS = 3  # fewer accepted pairs than this is not a pattern
_RELIABLE_MAX_SPREAD_STOPS = 0.5


class LightingSetup(BaseModel):
    sun_inclination_deg: float  # height of the directional light above the horizon
    cloud_cover: CloudCover
    atmosphere: Atmosphere
    luminance: float  # overall scene luminance as tuned for Lumen; must be kept
    lumen_ratio_stops: float  # directional over skylight, as tuned for Lumen
    ratio_stops: float | None = None  # chosen for Pathtrace; None until someone tunes it

    @computed_field
    @property
    def skylight_intensity(self) -> float | None:
        """Skylight share of the luminance for the chosen ratio."""
        if self.ratio_stops is None:
            return None
        return round(self.luminance / (1 + 2**self.ratio_stops), 2)

    @computed_field
    @property
    def directional_intensity(self) -> float | None:
        if self.ratio_stops is None or self.skylight_intensity is None:
            return None
        return round(self.luminance - self.skylight_intensity, 2)


class PairBrightness(BaseModel):
    """How much brighter the path-traced still is than the Lumen still, in percent."""

    pathtrace_vs_lumen_pct: int
    before_tuning_pct: int | None  # the same figure before the lights were re-tuned
    source: str


class TrainingPair(BaseModel):
    id: str
    shot_name: str
    set_name: str
    scene: str  # preview hint for the UI
    source: FootageSource
    frame_count: int
    lumen_path: str
    pathtrace_path: str
    lighting: LightingSetup
    materials_checked: bool = False
    ratio_from_pattern: bool = False  # the ratio was filled in from accepted pairs
    status: PairStatus = PairStatus.NEEDS_TUNING
    review: Review | None = None
    # Real stills of the pair taken from project documents, by name -> URL.
    stills: dict[str, str] = Field(default_factory=dict)
    stills_source: str | None = None
    brightness: PairBrightness | None = None


class LightPattern(BaseModel):
    """What the accepted pairs say about the light ratio for one kind of sky."""

    cloud_cover: CloudCover
    accepted_pairs: int
    mean_ratio_stops: float | None
    spread_stops: float | None  # highest minus lowest
    reliable: bool  # enough pairs, and they agree


def find_patterns(pairs: Iterable[TrainingPair]) -> list[LightPattern]:
    """Group accepted pairs by cloud cover and report whether their ratios agree."""
    accepted = [pair for pair in pairs if pair.status is PairStatus.ACCEPTED]
    patterns = []
    for cover in CloudCover:
        ratios = [
            pair.lighting.ratio_stops
            for pair in accepted
            if pair.lighting.cloud_cover is cover and pair.lighting.ratio_stops is not None
        ]
        if not ratios:
            patterns.append(_no_pattern(cover))
            continue
        spread = max(ratios) - min(ratios)
        patterns.append(
            LightPattern(
                cloud_cover=cover,
                accepted_pairs=len(ratios),
                mean_ratio_stops=round(sum(ratios) / len(ratios), 2),
                spread_stops=round(spread, 2),
                reliable=len(ratios) >= _RELIABLE_MIN_PAIRS
                and spread <= _RELIABLE_MAX_SPREAD_STOPS,
            )
        )
    return patterns


def _no_pattern(cover: CloudCover) -> LightPattern:
    return LightPattern(
        cloud_cover=cover,
        accepted_pairs=0,
        mean_ratio_stops=None,
        spread_stops=None,
        reliable=False,
    )
