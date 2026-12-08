"""Fonctions AHP partagées (lot 11.1) : critères en paramètre."""

import pytest
from django.core.exceptions import ValidationError

from apps.common import ahp

SIX = ("A", "B", "C", "D", "E", "F")


def consistent_six():
    """Poids 0,4 / 0,2 / 0,1 / 0,1 / 0,1 / 0,1 : rapports 2, 4 et 1."""
    target = dict(zip(SIX, (0.4, 0.2, 0.1, 0.1, 0.1, 0.1), strict=True))
    return {
        pair: target[pair.split(":")[0]] / target[pair.split(":")[1]] for pair in ahp.pairs(SIX)
    }


def test_pairs_of_six_criteria():
    assert len(ahp.pairs(SIX)) == 15
    assert ahp.pairs(SIX)[0] == "A:B"


def test_consistent_matrix_of_six_criteria_gives_back_its_weights():
    result = ahp.evaluate(consistent_six(), SIX)
    expected = (0.4, 0.2, 0.1, 0.1, 0.1, 0.1)
    for code, value in zip(SIX, expected, strict=True):
        assert result["weights"][code] == pytest.approx(value, abs=1e-6)
    assert result["consistency_ratio"] == pytest.approx(0, abs=1e-6)


def test_random_index_of_six():
    assert ahp.RANDOM_INDEX[6] == pytest.approx(1.24)


def test_value_outside_the_scale_is_refused():
    with pytest.raises(ValidationError):
        ahp.matrix({"A:B": 10}, SIX)
    with pytest.raises(ValidationError):
        ahp.matrix({"A:Z": 2}, SIX)
