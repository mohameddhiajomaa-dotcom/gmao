"""Points de mesure (lot 27.1, E82) : seuils ordonnés, unicités, état d'une valeur."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.monitoring.models import MeasurementPoint, PointStatus

ORDER = ("alarm_low", "warning_low", "warning_high", "alarm_high")


def status_for(point: MeasurementPoint, value) -> str:
    """ALARM hors [alarm_low, alarm_high], sinon WARNING hors [warning_low, warning_high]
    (bornes incluses : la valeur égale au seuil est encore dans la plage)."""
    value = Decimal(value)
    if (point.alarm_low is not None and value < point.alarm_low) or (
        point.alarm_high is not None and value > point.alarm_high
    ):
        return PointStatus.ALARM
    if (point.warning_low is not None and value < point.warning_low) or (
        point.warning_high is not None and value > point.warning_high
    ):
        return PointStatus.WARNING
    return PointStatus.NORMAL


def threshold_errors(row) -> dict[str, list[str]]:
    """Seuils dans l'ordre alarme basse ≤ alerte basse ≤ alerte haute ≤ alarme haute."""
    errors: dict[str, list[str]] = {}
    previous = None
    for field in ORDER:
        value = getattr(row, field)
        if value is None:
            continue
        if previous is not None and value < previous[1]:
            errors[field] = [
                _("Doit être supérieur ou égal au seuil « %(other)s ».")
                % {"other": type(row)._meta.get_field(previous[0]).verbose_name}
            ]
        previous = (field, value)
    return errors


def _validate(point: MeasurementPoint) -> None:
    errors: dict[str, list[str]] = {}
    point.code = (point.code or "").strip().upper()
    point.name = (point.name or "").strip()
    point.external_tag = (point.external_tag or "").strip()
    if not point.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not point.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    asset = point.asset
    if point.measure_type_id and (
        point.measure_type.domain != "measure_type"
        or point.measure_type.organisation_id != asset.site.organisation_id
    ):
        errors["measure_type"] = [_("Type de mesure inconnu.")]
    if point.unit_id and point.unit.organisation_id != asset.site.organisation_id:
        errors["unit"] = [_("Unité inconnue.")]
    errors.update(threshold_errors(point))
    others = MeasurementPoint.objects.exclude(pk=point.pk)
    if point.code and others.filter(asset=asset, code=point.code).exists():
        errors["code"] = [_("Ce code existe déjà sur cet équipement.")]
    if (
        point.external_tag
        and others.filter(
            organisation_id=asset.site.organisation_id, external_tag=point.external_tag
        ).exists()
    ):
        errors["external_tag"] = [_("Cet identifiant de capteur est déjà utilisé.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def save_point(point: MeasurementPoint, *, user) -> MeasurementPoint:
    point.site_id = point.asset.site_id
    point.organisation_id = point.asset.site.organisation_id
    _validate(point)
    if point._state.adding:
        point.created_by = user
    point.updated_by = user
    point.save()
    return point


@transaction.atomic
def delete_point(point: MeasurementPoint, *, user) -> None:
    point.delete(user=user)
