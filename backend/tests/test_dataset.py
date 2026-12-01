"""Rules for building the training set."""

import pytest

from vp_studio.container import Container
from vp_studio.domain.dataset import find_patterns
from vp_studio.domain.enums import CloudCover, PairStatus, ReviewDecision
from vp_studio.domain.errors import InvalidStateError

UNTUNED_CLEAR = "pair_03"
UNTUNED_OVERCAST = "pair_08"
AT_THE_GATE = "pair_09"
ACCEPTED = "pair_01"


def test_ratio_keeps_the_overall_luminance(container: Container) -> None:
    pair = container.dataset.tune(UNTUNED_CLEAR, ratio_stops=3.0, materials_checked=None)

    light = pair.lighting
    assert light.skylight_intensity + light.directional_intensity == pytest.approx(light.luminance)
    assert light.directional_intensity / light.skylight_intensity == pytest.approx(8, rel=0.01)


def test_pair_needs_ratio_and_material_check_before_the_gate(container: Container) -> None:
    with pytest.raises(InvalidStateError, match="light ratio"):
        container.dataset.submit_for_gate(UNTUNED_CLEAR)

    container.dataset.tune(UNTUNED_CLEAR, ratio_stops=3.0, materials_checked=None)
    with pytest.raises(InvalidStateError, match="materials"):
        container.dataset.submit_for_gate(UNTUNED_CLEAR)

    container.dataset.tune(UNTUNED_CLEAR, ratio_stops=None, materials_checked=True)
    assert container.dataset.submit_for_gate(UNTUNED_CLEAR).status is PairStatus.AWAITING_GATE


def test_gate_rejection_needs_a_note_and_reopens_the_pair(container: Container) -> None:
    with pytest.raises(InvalidStateError, match="what needs to change"):
        container.dataset.review(AT_THE_GATE, ReviewDecision.REJECT, "Lead", None)

    pair = container.dataset.review(AT_THE_GATE, ReviewDecision.REJECT, "Lead", "Too flat.")
    assert pair.status is PairStatus.REJECTED

    retuned = container.dataset.tune(AT_THE_GATE, ratio_stops=2.6, materials_checked=None)
    assert retuned.status is PairStatus.NEEDS_TUNING and retuned.review is None


def test_accepted_pair_is_locked(container: Container) -> None:
    with pytest.raises(InvalidStateError, match="no longer be changed"):
        container.dataset.tune(ACCEPTED, ratio_stops=1.0, materials_checked=None)


def test_pattern_needs_three_pairs_that_agree(container: Container) -> None:
    patterns = {p.cloud_cover: p for p in find_patterns(container.dataset.overview().pairs)}

    assert patterns[CloudCover.OVERCAST].reliable  # three accepted pairs within 0.5 stops
    assert patterns[CloudCover.OVERCAST].mean_ratio_stops == pytest.approx(0.2)
    assert not patterns[CloudCover.CLEAR].reliable  # only two accepted pairs


def test_pattern_fills_in_the_ratio_only_when_reliable(container: Container) -> None:
    pair = container.dataset.apply_pattern(UNTUNED_OVERCAST)
    assert pair.lighting.ratio_stops == pytest.approx(0.2) and pair.ratio_from_pattern

    with pytest.raises(InvalidStateError, match="no reliable pattern"):
        container.dataset.apply_pattern(UNTUNED_CLEAR)
