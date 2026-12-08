"""Compteurs, relevés et durée de vie des composants de démonstration (lot 15).

Un compteur d'heures sur chaque machine en service (plus un compteur de cycles sur les presses),
relevé tous les 14 jours sur 18 mois au rythme des postes ; durée de vie prévue sur les
composants (en heures) ; quelques composants au-delà de 90 % (alerte déjà émise) et entre 75 et
90 %. Idempotent ; aucun e-mail."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, Meter, MeterReading
from apps.assets.services import meters
from apps.core.models import Organisation
from apps.core.services.notifications import suppressed

HISTORY_DAYS = 546
STEP_DAYS = 14
LIVES = (Decimal(8000), Decimal(12000), Decimal(20000), Decimal(30000))
WORN = (Decimal("0.93"), Decimal("0.95"), Decimal("0.91"))
TIRED = (Decimal("0.80"), Decimal("0.84"), Decimal("0.78"))


def _summary(org) -> str:
    count = Meter.objects.filter(asset__site__organisation=org).count()
    readings = MeterReading.objects.filter(meter__asset__site__organisation=org).count()
    worn = sum(
        1
        for component in Asset.objects.filter(
            site__organisation=org, node_type="COMPONENT", expected_life_value__gt=0
        )
        if component.usage_since_install >= component.expected_life_value * Decimal("0.9")
    )
    return f"compteurs : {count} compteurs, {readings} relevés, {worn} composants en fin de vie"


@transaction.atomic
def seed_meters(org: Organisation) -> str:
    if Meter.all_objects.filter(asset__site__organisation=org).exists():
        return _summary(org)
    zone = ZoneInfo(org.timezone or "Africa/Tunis")
    today = timezone.localdate()
    start = today - timedelta(days=HISTORY_DAYS)
    machines = list(
        Asset.objects.filter(site__organisation=org, node_type="MACHINE")
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .order_by("code")
    )
    with suppressed():
        components = Asset.objects.filter(
            site__organisation=org, node_type="COMPONENT", expected_life_value__isnull=True
        ).exclude(status=AssetStatus.DECOMMISSIONED)
        for index, component in enumerate(components.order_by("code")):
            Asset.objects.filter(pk=component.pk).update(
                expected_life_value=LIVES[index % len(LIVES)], expected_life_unit="HOURS"
            )
        for index, machine in enumerate(machines):
            shifts = machine.shifts_per_day or 2
            hours_per_day = Decimal(shifts) * Decimal("7.5") * Decimal(5) / Decimal(7)
            hours_per_day *= Decimal("0.85") + Decimal(index % 5) * Decimal("0.05")
            counters = [
                (
                    meters.save_meter(
                        Meter(
                            asset=machine,
                            code="H",
                            name="Heures de marche",
                            meter_type="RUNNING_HOURS",
                        )
                    ),
                    Decimal(8000 + 1500 * (index % 7)),
                    hours_per_day,
                )
            ]
            if machine.code.startswith("PR"):
                rate = machine.nominal_rate_per_hour or Decimal(600)
                counters.append(
                    (
                        meters.save_meter(
                            Meter(
                                asset=machine,
                                code="CY",
                                name="Coups de presse",
                                meter_type="CYCLES",
                            )
                        ),
                        Decimal(2_000_000 + 250_000 * index),
                        hours_per_day * Decimal(rate),
                    )
                )
            for counter, value, per_day in counters:
                day = start
                while day <= today:
                    read_at = datetime.combine(day, time(7, 30), tzinfo=zone)
                    if read_at > timezone.now():  # avant 7 h 30, pas de relevé du jour
                        break
                    meters.add_reading(
                        counter,
                        value=value.quantize(Decimal("0.1")),
                        read_at=read_at,
                    )
                    value += per_day * STEP_DAYS
                    day += timedelta(days=STEP_DAYS)
        # Usage consommé avant la pose des compteurs : quelques composants en fin de vie.
        candidates = list(
            Asset.objects.filter(
                site__organisation=org, node_type="COMPONENT", expected_life_unit="HOURS"
            )
            .exclude(status=AssetStatus.DECOMMISSIONED)
            .order_by("code")[: len(WORN) + len(TIRED)]
        )
        now = timezone.now()
        for component, ratio in zip(candidates, WORN + TIRED, strict=False):
            Asset.objects.filter(pk=component.pk).update(
                usage_since_install=(component.expected_life_value * ratio).quantize(Decimal("1")),
                life_alert_sent_at=now if ratio >= Decimal("0.9") else None,
            )
    return _summary(org)
