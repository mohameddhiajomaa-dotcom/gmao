"""Pondération des critères de classement des fournisseurs (lot 10.2), par AHP.

Les calculs sont dans `apps.common.ahp` (partagés avec la classification des articles)."""

from decimal import Decimal

from django.db import transaction
from django.utils.translation import gettext as _

from apps.common import ahp as common
from apps.common.ahp import MAX_CR, RANDOM_INDEX, SCALE, consistency, weights
from apps.common.exceptions import BusinessRuleError
from apps.purchasing.models import SupplierScoring

CRITERIA = ("PRICE", "LEAD_TIME", "ON_TIME", "CONFORMITY")
PAIRS = common.pairs(CRITERIA)

__all__ = [
    "CRITERIA",
    "MAX_CR",
    "PAIRS",
    "RANDOM_INDEX",
    "SCALE",
    "consistency",
    "current",
    "evaluate",
    "matrix",
    "normalize",
    "save",
    "weights",
]


def normalize(comparisons: dict | None) -> dict[str, float]:
    return common.normalize(comparisons, CRITERIA)


def matrix(comparisons: dict | None) -> list[list[float]]:
    return common.matrix(comparisons, CRITERIA)


def evaluate(comparisons: dict | None) -> dict:
    return common.evaluate(comparisons, CRITERIA)


def current(organisation) -> SupplierScoring:
    """Pondération de l'organisation ; créée à égalité (toutes les paires à 1) au premier accès."""
    scoring, _created = SupplierScoring.objects.get_or_create(
        organisation=organisation,
        defaults={
            "comparisons": normalize({}),
            "weights": evaluate({})["weights"],
            "consistency_ratio": Decimal(0),
        },
    )
    return scoring


@transaction.atomic
def save(organisation, comparisons: dict, *, user) -> SupplierScoring:
    """Enregistre les comparaisons et leurs poids ; refusé (rien ne change) si incohérent."""
    values = normalize(comparisons)
    result = evaluate(values)
    if not result["consistent"]:
        raise BusinessRuleError(
            _("Comparaisons incohérentes (ratio %(ratio)s > 0,10) : revoyez-les.")
            % {"ratio": f"{result['consistency_ratio']:.2f}"},
            code="inconsistent",
        )
    scoring = SupplierScoring.objects.select_for_update().get(pk=current(organisation).pk)
    scoring.comparisons = values
    scoring.weights = result["weights"]
    scoring.consistency_ratio = Decimal(str(result["consistency_ratio"]))
    scoring.updated_by = user
    scoring.save()
    return scoring
