"""In-memory store of training pairs, loaded from a seed file of demo values."""

from importlib import resources

from pydantic import TypeAdapter

from vp_studio.domain.dataset import TrainingPair
from vp_studio.domain.errors import NotFoundError

_SEED_FILE = "training_pairs.json"
_PAIRS = TypeAdapter(list[TrainingPair])


def _load_seed() -> dict[str, TrainingPair]:
    raw = resources.files("vp_studio.seed").joinpath(_SEED_FILE).read_text(encoding="utf-8")
    return {pair.id: pair for pair in _PAIRS.validate_json(raw)}


class InMemoryTrainingPairRepository:
    def __init__(self) -> None:
        self._pairs = _load_seed()

    def get(self, pair_id: str) -> TrainingPair:
        try:
            return self._pairs[pair_id]
        except KeyError:
            raise NotFoundError(f"Training pair '{pair_id}' does not exist.") from None

    def list_all(self) -> list[TrainingPair]:
        return list(self._pairs.values())

    def reset(self) -> None:
        self._pairs = _load_seed()
