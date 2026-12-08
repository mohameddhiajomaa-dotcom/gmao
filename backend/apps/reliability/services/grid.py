"""Grille AMDEC de l'organisation (lot 22.1, E77) : échelles G, F, D et seuils sur C."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils.translation import gettext as _

from apps.reliability.models import FmeaGrid, FmeaLine

SCALES = (
    ("severity_scale", ("severity", "severity_after"), _("gravité")),
    ("occurrence_scale", ("occurrence", "occurrence_after"), _("fréquence")),
    ("detection_scale", ("detection", "detection_after"), _("non-détection")),
)
MIN_LEVELS, MAX_LEVELS = 2, 10


def for_organisation(organisation) -> FmeaGrid:
    grid, _created = FmeaGrid.objects.get_or_create(organisation=organisation)
    return grid


def max_criticality(grid: FmeaGrid) -> int:
    return len(grid.severity_scale) * len(grid.occurrence_scale) * len(grid.detection_scale)


def band(grid: FmeaGrid, criticality: int | None) -> str:
    """« OK » sous le seuil d'action, « WATCH » jusqu'au seuil critique, « CRITICAL » au-delà."""
    if criticality is None:
        return ""
    if criticality >= grid.critical_threshold:
        return "CRITICAL"
    if criticality >= grid.acceptable_threshold:
        return "WATCH"
    return "OK"


def _check_scale(rows, label: str) -> list[str]:
    errors = []
    if not isinstance(rows, list) or not MIN_LEVELS <= len(rows) <= MAX_LEVELS:
        return [
            _("L'échelle de %(scale)s a de %(low)s à %(high)s niveaux.")
            % {"scale": label, "low": MIN_LEVELS, "high": MAX_LEVELS}
        ]
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or row.get("level") != index:
            errors.append(
                _("Les niveaux de %(scale)s vont de 1 à n, dans l'ordre.") % {"scale": label}
            )
            break
        if not str(row.get("label") or "").strip():
            errors.append(_("Chaque niveau de %(scale)s a un libellé.") % {"scale": label})
            break
    return errors


@transaction.atomic
def save_grid(
    grid: FmeaGrid,
    *,
    user,
    severity_scale,
    occurrence_scale,
    detection_scale,
    acceptable_threshold: int,
    critical_threshold: int,
) -> FmeaGrid:
    values = {
        "severity_scale": severity_scale,
        "occurrence_scale": occurrence_scale,
        "detection_scale": detection_scale,
    }
    errors: dict[str, list[str]] = {}
    lines = FmeaLine.objects.filter(fmea__organisation_id=grid.organisation_id)
    for field, rated, label in SCALES:
        problems = _check_scale(values[field], label)
        if not problems:
            used = max((lines.aggregate(top=Max(name))["top"] or 0 for name in rated), default=0)
            if used > len(values[field]):
                problems.append(
                    _("L'échelle de %(scale)s ne descend pas sous la note %(used)s, déjà utilisée.")
                    % {"scale": label, "used": used}
                )
        if problems:
            errors[field] = problems
    if errors:
        raise ValidationError(errors)
    cleaned = {
        field: [
            {
                "level": row["level"],
                "label": str(row["label"]).strip(),
                "description": str(row.get("description") or "").strip(),
            }
            for row in values[field]
        ]
        for field in values
    }
    top = (
        len(cleaned["severity_scale"])
        * len(cleaned["occurrence_scale"])
        * len(cleaned["detection_scale"])
    )
    if not 1 < acceptable_threshold <= critical_threshold <= top:
        raise ValidationError(
            {
                "critical_threshold": [
                    _("Seuils attendus : 1 < seuil d'action ≤ seuil critique ≤ %(top)s.")
                    % {"top": top}
                ]
            }
        )
    for field, rows in cleaned.items():
        setattr(grid, field, rows)
    grid.acceptable_threshold = acceptable_threshold
    grid.critical_threshold = critical_threshold
    grid.updated_by = user
    grid.save()
    return grid
