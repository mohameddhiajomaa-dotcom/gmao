"""Compteurs et relevés (lot 15, SPEC 2.4).

Un relevé est une valeur cumulée, croissante sauf « remise à zéro » (compteur remplacé) ; il ne
peut pas être daté avant le dernier relevé ni dans le futur. Chaque relevé met à jour la valeur
actuelle, la moyenne par jour (90 derniers jours) et l'usage des composants (D17, règle 19)."""

from datetime import datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import Meter, MeterReading, MeterType, ReadingSource
from apps.common.exceptions import BusinessRuleError

AVERAGE_WINDOW_DAYS = 90
_reading_listeners: list = []


def register_reading_listener(listener) -> None:
    """`listener(meter, reading)` après chaque relevé (préventif sur compteur, lot 16.1) :
    `assets` n'importe pas les apps qui l'écoutent."""
    if listener not in _reading_listeners:
        _reading_listeners.append(listener)


LIFE_UNIT_METER = {"HOURS": MeterType.RUNNING_HOURS, "CYCLES": MeterType.CYCLES}


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


@transaction.atomic
def save_meter(meter: Meter, *, actor=None) -> Meter:
    errors: dict[str, list[str]] = {}
    meter.code = (meter.code or "").strip().upper()
    meter.name = (meter.name or "").strip()
    meter.unit = (meter.unit or "").strip()
    if not meter.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not meter.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    if meter.meter_type not in MeterType.values:
        errors["meter_type"] = [_("Type inconnu.")]
    duplicate = Meter.objects.filter(asset_id=meter.asset_id, code__iexact=meter.code)
    if not meter._state.adding:
        duplicate = duplicate.exclude(pk=meter.pk)
    if meter.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur cette machine.")]
    if errors:
        raise ValidationError(errors)
    if not meter.unit:
        meter.unit = {"RUNNING_HOURS": "h", "CYCLES": "cycles", "DISTANCE": "km"}.get(
            meter.meter_type, ""
        )
    _stamp(meter, actor)
    meter.save()
    return meter


@transaction.atomic
def delete_meter(meter: Meter, *, actor=None) -> None:
    if meter.readings.exists():
        raise BusinessRuleError(
            _("Ce compteur a des relevés : il ne peut pas être supprimé."), code="in_use"
        )
    meter.delete(user=actor)


def _average(meter: Meter, last: MeterReading) -> Decimal | None:
    since = last.read_at - timedelta(days=AVERAGE_WINDOW_DAYS)
    readings = meter.readings.filter(read_at__lt=last.read_at)
    base = readings.filter(read_at__gte=since).order_by("read_at").first()
    base = base or readings.order_by("-read_at").first()
    if base is None:
        return None
    days = Decimal((last.read_at - base.read_at).total_seconds()) / Decimal(86400)
    if days <= 0:
        return None
    total = meter.readings.filter(read_at__gt=base.read_at, read_at__lte=last.read_at).aggregate(
        total=Sum("delta")
    )["total"] or Decimal(0)
    return (total / days).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


@transaction.atomic
def add_reading(
    meter: Meter,
    *,
    value,
    read_at: datetime | None = None,
    is_reset: bool = False,
    source: str = ReadingSource.MANUAL,
    work_order=None,
    actor=None,
) -> MeterReading:
    from apps.assets.services import usage

    meter = Meter.objects.select_for_update().get(pk=meter.pk)
    value = Decimal(value)
    read_at = read_at or timezone.now()
    errors: dict[str, list[str]] = {}
    if value < 0:
        errors["value"] = [_("La valeur ne peut pas être négative.")]
    if read_at > timezone.now() + timedelta(minutes=5):
        errors["read_at"] = [_("Un relevé ne peut pas être daté dans le futur.")]
    last = meter.readings.order_by("-read_at", "-id").first()
    if last is not None and read_at < last.read_at:
        errors["read_at"] = [
            _("Un relevé plus récent existe déjà : saisissez les relevés dans l'ordre.")
        ]
    if last is not None and not is_reset and value < last.value:
        errors["value"] = [
            _(
                "La valeur est inférieure au dernier relevé (%(last)s) : cochez "
                "« remise à zéro » si le compteur a été remplacé."
            )
            % {"last": last.value}
        ]
    if errors:
        raise ValidationError(errors)
    if last is None:
        delta = Decimal(0)
    else:
        delta = value if is_reset else value - last.value
    reading = MeterReading.objects.create(
        meter=meter,
        value=value,
        delta=delta,
        read_at=read_at,
        is_reset=is_reset,
        source=source,
        work_order=work_order,
        created_by=actor,
    )
    meter.current_value = value
    meter.last_reading_at = read_at
    meter.avg_daily_usage = _average(meter, reading)
    meter.save(update_fields=["current_value", "last_reading_at", "avg_daily_usage", "updated_at"])
    if delta > 0:
        usage.apply_delta(meter, delta, at=read_at)
    for listener in _reading_listeners:
        listener(meter, reading)
    return reading


def machine_meter(machine, life_unit: str) -> Meter | None:
    """Compteur de la machine qui mesure la durée de vie `life_unit` (heures ou cycles)."""
    meter_type = LIFE_UNIT_METER.get(life_unit)
    if meter_type is None:
        return None
    return Meter.objects.filter(asset=machine, meter_type=meter_type).order_by("code").first()
