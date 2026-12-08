"""Jeu de démonstration de la surveillance (lot 27.2, E82).

Une vingtaine de points de mesure sur des machines de Sfax et de Sousse, six mois de relevés
(quatre par jour) écrits en masse (sans passer par les alertes), puis le dernier relevé de chaque
point par le service : les alertes actuelles et la DI d'alarme naissent comme en vrai. La presse
PR-400 dérive (vibration du palier en hausse sur six semaines) : elle sert aux lots 28 et 29. Un
plan préventif conditionnel sur cette vibration génère son OT à l'alarme. Rejouable (repère)."""

import math
import random
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, NodeType
from apps.core.models import LookupValue, Organisation, Site, UnitOfMeasure, User
from apps.core.services.notifications import suppressed
from apps.monitoring.models import Measurement, MeasurementPoint
from apps.monitoring.services import measurements, points

FLAG = "demo_monitoring"
DAYS = 180
PER_DAY = 4
TECHNICIAN = "technicien@demo.gmao"
MANAGER = "responsable@demo.gmao"
D = Decimal

# (site, machine, code, nom, type, unité, alerte bas, alerte haut, alarme bas, alarme haut,
#  action, base, bruit, dernière valeur imposée ou None)
POINTS = (
    (
        "SFX",
        "PR-400",
        "VIB-1",
        "Vibration palier moteur",
        "VIB",
        "mm/s",
        None,
        "4.5",
        None,
        "7.1",
        "ALERT_AND_WR",
        2.4,
        0.25,
        "7.6",
    ),
    (
        "SFX",
        "PR-400",
        "TEMP-1",
        "Température huile hydraulique",
        "TEMP",
        "°C",
        None,
        "60",
        None,
        "70",
        "ALERT",
        48,
        2.5,
        None,
    ),
    (
        "SFX",
        "PR-400",
        "PRESS-1",
        "Pression hydraulique",
        "PRESS",
        "bar",
        "175",
        "185",
        "170",
        "190",
        "ALERT",
        180,
        1.2,
        None,
    ),
    (
        "SFX",
        "PR-250",
        "VIB-1",
        "Vibration palier moteur",
        "VIB",
        "mm/s",
        None,
        "4.5",
        None,
        "7.1",
        "ALERT",
        2.1,
        0.2,
        None,
    ),
    (
        "SFX",
        "PR-250",
        "PRESS-1",
        "Pression hydraulique",
        "PRESS",
        "bar",
        "116",
        "124",
        "110",
        "130",
        "ALERT",
        120,
        1.0,
        None,
    ),
    (
        "SFX",
        "PR-630",
        "TEMP-1",
        "Température huile hydraulique",
        "TEMP",
        "°C",
        None,
        "60",
        None,
        "70",
        "ALERT",
        50,
        2.0,
        None,
    ),
    (
        "SFX",
        "CP-01",
        "TEMP-1",
        "Température de refoulement",
        "TEMP",
        "°C",
        None,
        "95",
        None,
        "105",
        "ALERT",
        86,
        2.5,
        "97",
    ),
    (
        "SFX",
        "CP-01",
        "AMP-1",
        "Courant moteur",
        "COURANT",
        "A",
        None,
        "62",
        None,
        "70",
        "ALERT",
        54,
        1.5,
        None,
    ),
    (
        "SFX",
        "CP-02",
        "TEMP-1",
        "Température de refoulement",
        "TEMP",
        "°C",
        None,
        "95",
        None,
        "105",
        "ALERT",
        84,
        2.5,
        None,
    ),
    (
        "SFX",
        "CU-01",
        "VIB-1",
        "Vibration broche",
        "VIB",
        "mm/s",
        None,
        "2.8",
        None,
        "4.5",
        "ALERT",
        1.4,
        0.15,
        None,
    ),
    (
        "SFX",
        "CU-02",
        "VIB-1",
        "Vibration broche",
        "VIB",
        "mm/s",
        None,
        "2.8",
        None,
        "4.5",
        "ALERT",
        1.5,
        0.15,
        None,
    ),
    (
        "SFX",
        "CU-03",
        "VIB-1",
        "Vibration broche",
        "VIB",
        "mm/s",
        None,
        "2.8",
        None,
        "4.5",
        "ALERT",
        1.3,
        0.15,
        None,
    ),
    (
        "SFX",
        "RS-01",
        "AMP-1",
        "Courant de soudage",
        "COURANT",
        "A",
        "180",
        "260",
        "150",
        "290",
        "ALERT",
        220,
        8,
        None,
    ),
    (
        "SFX",
        "CV-01",
        "AMP-1",
        "Courant moteur du convoyeur",
        "COURANT",
        "A",
        None,
        "14",
        None,
        "18",
        "ALERT",
        9.5,
        0.6,
        None,
    ),
    (
        "SOU",
        "CP-12",
        "TEMP-1",
        "Température de refoulement",
        "TEMP",
        "°C",
        None,
        "95",
        None,
        "105",
        "ALERT",
        83,
        2.5,
        None,
    ),
    (
        "SOU",
        "CP-12",
        "AMP-1",
        "Courant moteur",
        "COURANT",
        "A",
        None,
        "62",
        None,
        "70",
        "ALERT",
        52,
        1.5,
        None,
    ),
    (
        "SOU",
        "CB-01",
        "TEMP-1",
        "Température de cuisson",
        "TEMP",
        "°C",
        "175",
        "205",
        "165",
        "215",
        "ALERT",
        190,
        3,
        None,
    ),
    (
        "SOU",
        "CB-02",
        "TEMP-1",
        "Température de la cabine",
        "TEMP",
        "°C",
        "18",
        "30",
        "12",
        "35",
        "ALERT",
        24,
        1.5,
        None,
    ),
    (
        "SOU",
        "CV-11",
        "AMP-1",
        "Courant moteur du convoyeur",
        "COURANT",
        "A",
        None,
        "14",
        None,
        "18",
        "ALERT",
        10,
        0.6,
        None,
    ),
    (
        "SOU",
        "CV-12",
        "AMP-1",
        "Courant moteur du convoyeur",
        "COURANT",
        "A",
        None,
        "14",
        None,
        "18",
        "ALERT",
        10.5,
        0.6,
        None,
    ),
)
UNITS = {"mm/s": ("Millimètre par seconde", "OTHER"), "A": ("Ampère", "OTHER")}
DRIFT_DAYS = 45


def seed_monitoring(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return "surveillance : déjà en place"
    with transaction.atomic(), suppressed():
        summary = _seed(org)
        org.settings = {**(org.settings or {}), FLAG: True}
        org.save(update_fields=["settings"])
    return summary


def _unit(org, code: str):
    unit = UnitOfMeasure.objects.filter(organisation=org, code=code).first()
    if unit is None and code in UNITS:
        label, kind = UNITS[code]
        unit = UnitOfMeasure.objects.create(
            organisation=org, code=code, label=label, quantity_kind=kind
        )
    return unit


def _value(row, index: int, total: int, rng: random.Random) -> float:
    base, noise = row[11], row[12]
    daily = math.sin(index / PER_DAY * 2 * math.pi) * noise * 0.6
    value = base + daily + rng.gauss(0, noise)
    if row[1] == "PR-400" and row[2] == "VIB-1":
        start = total - DRIFT_DAYS * PER_DAY
        if index >= start:  # dérive du roulement : de 2,4 à 6,5 mm/s sur six semaines
            value += 4.1 * ((index - start) / (DRIFT_DAYS * PER_DAY)) ** 1.6
    return value


def _seed(org: Organisation) -> str:
    technician = User.objects.filter(organisation=org, email=TECHNICIAN).first()
    manager = User.objects.filter(organisation=org, email=MANAGER).first()
    types = {
        row.code: row for row in LookupValue.objects.filter(organisation=org, domain="measure_type")
    }
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    now = timezone.now().replace(minute=0, second=0, microsecond=0)
    total = DAYS * PER_DAY
    rng = random.Random(27)  # noqa: S311 (données de démonstration)
    created: list[tuple[MeasurementPoint, tuple]] = []
    for row in POINTS:
        site = sites.get(row[0])
        machine = (
            Asset.objects.filter(site=site, code=row[1], node_type=NodeType.MACHINE).first()
            if site
            else None
        )
        if machine is None or row[4] not in types:
            continue
        point = points.save_point(
            MeasurementPoint(
                asset=machine,
                code=row[2],
                name=row[3],
                measure_type=types[row[4]],
                unit=_unit(org, row[5]),
                warning_low=D(row[6]) if row[6] else None,
                warning_high=D(row[7]) if row[7] else None,
                alarm_low=D(row[8]) if row[8] else None,
                alarm_high=D(row[9]) if row[9] else None,
                alarm_action=row[10],
                external_tag=f"{row[1]}.{row[2]}",
            ),
            user=manager,
        )
        rows = []
        for index in range(total - 1):
            moment = now - timedelta(hours=(total - index) * 24 // PER_DAY)
            value = D(str(round(_value(row, index, total, rng), 2)))
            rows.append(
                Measurement(
                    point=point,
                    value=value,
                    measured_at=moment,
                    source="API",
                    status=points.status_for(point, value),
                )
            )
        Measurement.objects.bulk_create(rows, batch_size=2000)
        last = rows[-1]
        MeasurementPoint.objects.filter(pk=point.pk).update(
            last_value=last.value, last_status=last.status, last_measured_at=last.measured_at
        )
        created.append((point, row))
    plan = _conditional_plan(org, created)
    final = 0
    for point, row in created:
        value = row[13] or str(round(_value(row, total - 1, total, rng), 2))
        measurements.record(
            point, value, user=technician, measured_at=now - timedelta(minutes=30), source="ROUND"
        )
        final += 1
    count = Measurement.objects.filter(point__organisation=org).count()
    alerts = sum(1 for point, _row in created if point.alerts.exists())
    return (
        f"surveillance : {len(created)} points de mesure, {count} relevés sur {DAYS} jours, "
        f"{alerts} alertes ouvertes"
        + (f", plan conditionnel {plan.code}" if plan is not None else "")
    )


def _conditional_plan(org, created):
    """Plan préventif conditionnel sur la vibration de la presse PR-400 (alarme)."""
    from apps.preventive.models import JobPlan, JobPlanStatus, PMPlan
    from apps.preventive.services import plans

    point = next(
        (point for point, row in created if row[1] == "PR-400" and row[2] == "VIB-1"), None
    )
    kind = LookupValue.objects.filter(organisation=org, domain="wo_type", code="PCOND").first()
    jobs = JobPlan.objects.filter(organisation=org, status=JobPlanStatus.ACTIVE)
    job = jobs.filter(name__icontains="vibratoire").first() or jobs.order_by("code").first()
    if point is None or kind is None or job is None:
        return None
    return plans.save_plan(
        PMPlan(
            site=point.site,
            code="PM-PR400-VIB",
            name="Contrôle vibratoire sur alarme",
            job_plan=job,
            asset=point.asset,
            wo_type=kind,
            lead_time_days=0,
        ),
        triggers=[
            {
                "trigger_type": "CONDITION",
                "measurement_point": point,
                "condition_level": "ALARM",
            }
        ],
    )
