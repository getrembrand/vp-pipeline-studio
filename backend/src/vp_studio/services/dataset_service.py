"""Use cases for building the training set: tune a pair, send it to the gate, review it.

Every pair passes a human gate before it goes into training, as Whisper's document asks.
"""

from pydantic import BaseModel

from vp_studio.domain.dataset import (
    MAX_RATIO_STOPS,
    LightPattern,
    TrainingPair,
    find_patterns,
)
from vp_studio.domain.enums import PairStatus, ReviewDecision
from vp_studio.domain.errors import InvalidStateError
from vp_studio.domain.models import Review
from vp_studio.ports.repositories import TrainingPairRepository

_EDITABLE = frozenset({PairStatus.NEEDS_TUNING, PairStatus.REJECTED})


class DatasetOverview(BaseModel):
    pairs: list[TrainingPair]
    patterns: list[LightPattern]
    accepted: int
    target: int  # accepted pairs wanted before training


class DatasetService:
    def __init__(self, pairs: TrainingPairRepository, target_pairs: int) -> None:
        self._pairs = pairs
        self._target_pairs = target_pairs

    def overview(self) -> DatasetOverview:
        pairs = self._pairs.list_all()
        return DatasetOverview(
            pairs=pairs,
            patterns=find_patterns(pairs),
            accepted=sum(pair.status is PairStatus.ACCEPTED for pair in pairs),
            target=self._target_pairs,
        )

    def tune(
        self, pair_id: str, ratio_stops: float | None, materials_checked: bool | None
    ) -> TrainingPair:
        """Set the skylight to directional-light ratio, or tick the material check."""
        pair = self._editable(pair_id)
        if ratio_stops is not None:
            if not 0 <= ratio_stops <= MAX_RATIO_STOPS:
                raise InvalidStateError(
                    f"The ratio must be between 0 and {MAX_RATIO_STOPS:g} stops."
                )
            pair.lighting.ratio_stops = round(ratio_stops, 2)
            pair.ratio_from_pattern = False
        if materials_checked is not None:
            pair.materials_checked = materials_checked
        pair.status, pair.review = PairStatus.NEEDS_TUNING, None
        return pair

    def apply_pattern(self, pair_id: str) -> TrainingPair:
        """Fill in the ratio from accepted pairs with the same sky, if they agree."""
        pair = self._editable(pair_id)
        cover = pair.lighting.cloud_cover
        pattern = next(p for p in find_patterns(self._pairs.list_all()) if p.cloud_cover is cover)
        if not pattern.reliable or pattern.mean_ratio_stops is None:
            raise InvalidStateError(
                "There is no reliable pattern for this sky yet. Tune the pair by hand."
            )
        pair.lighting.ratio_stops = pattern.mean_ratio_stops
        pair.ratio_from_pattern = True
        pair.status, pair.review = PairStatus.NEEDS_TUNING, None
        return pair

    def submit_for_gate(self, pair_id: str) -> TrainingPair:
        pair = self._editable(pair_id)
        if pair.lighting.ratio_stops is None:
            raise InvalidStateError("Set the light ratio before sending the pair to the gate.")
        if not pair.materials_checked:
            raise InvalidStateError("Check the materials before sending the pair to the gate.")
        pair.status, pair.review = PairStatus.AWAITING_GATE, None
        return pair

    def review(
        self, pair_id: str, decision: ReviewDecision, reviewer: str, note: str | None
    ) -> TrainingPair:
        pair = self._pairs.get(pair_id)
        if pair.status is not PairStatus.AWAITING_GATE:
            raise InvalidStateError(f"{pair.shot_name} is not waiting at the gate.")
        if decision is ReviewDecision.REJECT and not (note and note.strip()):
            raise InvalidStateError("Please say what needs to change when rejecting a pair.")

        pair.review = Review(decision=decision, reviewer=reviewer, note=note)
        accepted = decision is ReviewDecision.APPROVE
        pair.status = PairStatus.ACCEPTED if accepted else PairStatus.REJECTED
        return pair

    def reset(self) -> None:
        self._pairs.reset()

    def _editable(self, pair_id: str) -> TrainingPair:
        pair = self._pairs.get(pair_id)
        if pair.status not in _EDITABLE:
            raise InvalidStateError(
                f"{pair.shot_name} is '{pair.status.value}' and can no longer be changed."
            )
        return pair
