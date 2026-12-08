"""Criticité A/B/C calculée par une grille pondérée (SPEC 2.1)."""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.assets.models import Asset, Criticality
from apps.assets.models.criticality import (
    CRITERION_CODES,
    CriticalityAssessment,
    CriticalityGrid,
)

MIN_SCORE, MAX_SCORE = 1, 4
MAX_WEIGHT = 10
CENT = Decimal("0.01")


def get_grid(organisation) -> CriticalityGrid:
    grid, _created = CriticalityGrid.objects.get_or_create(organisation=organisation)
    return grid


def _is_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _check_scores(scores) -> None:
    valid = (
        isinstance(scores, dict)
        and set(scores) == set(CRITERION_CODES)
        and all(_is_int(v) and MIN_SCORE <= v <= MAX_SCORE for v in scores.values())
    )
    if not valid:
        raise ValidationError({"scores": [_("Notez chaque critère de 1 à 4.")]})


def compute(grid: CriticalityGrid, scores: dict) -> tuple[Decimal, str]:
    """Note pondérée (arrondie au centième) et classe : A ≥ seuil A, B ≥ seuil B, sinon C."""
    total_weight = sum(grid.weights[code] for code in CRITERION_CODES)
    weighted = sum(grid.weights[code] * scores[code] for code in CRITERION_CODES)
    score = (Decimal(weighted) / Decimal(total_weight)).quantize(CENT, rounding=ROUND_HALF_UP)
    if score >= grid.threshold_a:
        return score, Criticality.A
    if score >= grid.threshold_b:
        return score, Criticality.B
    return score, Criticality.C


@transaction.atomic
def update_grid(
    grid: CriticalityGrid, *, weights: dict, threshold_a, threshold_b, user=None
) -> CriticalityGrid:
    errors: dict[str, list[str]] = {}
    weights_ok = (
        isinstance(weights, dict)
        and set(weights) == set(CRITERION_CODES)
        and all(_is_int(v) and 0 <= v <= MAX_WEIGHT for v in weights.values())
        and sum(weights.values()) > 0
    )
    if not weights_ok:
        errors["weights"] = [
            _("Donnez un poids de 0 à 10 à chaque critère, au moins un poids non nul.")
        ]
    threshold_a, threshold_b = Decimal(threshold_a), Decimal(threshold_b)
    if not (MIN_SCORE <= threshold_b < threshold_a <= MAX_SCORE):
        errors["threshold_a"] = [_("Le seuil A doit dépasser le seuil B, entre 1 et 4.")]
    if errors:
        raise ValidationError(errors)
    grid.weights = {code: weights[code] for code in CRITERION_CODES}
    grid.threshold_a = threshold_a
    grid.threshold_b = threshold_b
    grid.updated_by = user
    grid.save()
    return grid


@transaction.atomic
def assess(asset: Asset, scores: dict, comment: str = "", *, user=None) -> CriticalityAssessment:
    _check_scores(scores)
    current = Asset.objects.select_for_update().get(pk=asset.pk)
    grid = get_grid(current.site.organisation)
    weighted_score, result = compute(grid, scores)
    assessment = CriticalityAssessment.objects.create(
        asset=current,
        grid=grid,
        scores={code: scores[code] for code in CRITERION_CODES},
        weighted_score=weighted_score,
        result=result,
        assessed_by=user,
        comment=(comment or "").strip(),
        created_by=user,
        updated_by=user,
    )
    current.criticality = result
    current.criticality_score = weighted_score
    current.version += 1
    current.updated_by = user
    current.save()
    return assessment
