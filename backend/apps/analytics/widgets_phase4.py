"""Widgets de la phase 4 : alertes de mesure ouvertes (lot 27.1, E82), santé des machines
(lot 28, E83), prédictif (lot 29.1, E85).

Importé en fin de `widgets` (utilise ses aides)."""

import math

from django.db.models import Case, IntegerField, Value, When
from django.utils.translation import gettext as _

from apps.analytics import widgets as base
from apps.analytics.services import filters as flt
from apps.analytics.widgets_supply import _item

VIEW_ALERT = "monitoring.view_measurementalert"


def open_alerts(user, filters) -> dict:
    """Alertes de mesure non closes : alarmes d'abord, puis les plus récentes."""
    from apps.monitoring.models import AlertStatus, MeasurementAlert

    rows = (
        MeasurementAlert.objects.filter(
            site_id__in=base._site_ids(user, VIEW_ALERT, filters),
        )
        .exclude(status=AlertStatus.CLOSED)
        .select_related("point__asset", "point__unit")
        .annotate(
            rank=Case(
                When(level="ALARM", then=Value(0)), default=Value(1), output_field=IntegerField()
            )
        )
        .order_by("rank", "-raised_at")
    )
    items = []
    for alert in rows[: base.LIMIT]:
        point = alert.point
        unit = point.unit.code if point.unit_id else ""
        item = _item(
            alert.pk,
            "measurement_alert",
            point.asset.code,
            point.name,
            f"{alert.last_value.normalize()} {unit}".strip(),
            state=alert.level,
            color="#dc2626" if alert.level == "ALARM" else "#d97706",
            date=alert.raised_at,
        )
        item["state_label"] = alert.get_level_display()
        items.append(item)
    values = [
        base._value("alarm", _("Alarmes"), rows.filter(level="ALARM").count()),
        base._value("warning", _("Alertes"), rows.filter(level="WARNING").count()),
        base._value(
            "acknowledged", _("Acquittées"), rows.filter(status=AlertStatus.ACKNOWLEDGED).count()
        ),
    ]
    return base._result("open_alerts", rows.count(), items, values)


VIEW_HEALTH = "monitoring.view_measurementpoint"
BAND_COLORS = {"CRITICAL": "#dc2626", "WATCH": "#d97706", "GOOD": "#15803d"}


def machine_health(user, filters) -> dict:
    """Santé des machines (lot 28) : machines de criticité A et B à traiter ou à surveiller, les
    plus critiques puis les plus mauvaises d'abord ; nombre de machines par bande."""
    from apps.assets.models import Asset, NodeType
    from apps.monitoring.services import health

    machines = list(
        Asset.objects.filter(
            site_id__in=base._site_ids(user, VIEW_HEALTH, filters), node_type=NodeType.MACHINE
        )
        .exclude(status="DECOMMISSIONED")
        .select_related("site")
    )
    keys = flt.machine_keys(filters)
    if keys is not None:
        machines = [machine for machine in machines if machine.path[:32] in keys]
    results = health.compute_many(machines)
    labels = {"CRITICAL": _("À traiter"), "WATCH": _("À surveiller"), "GOOD": _("Bon état")}
    watched = sorted(
        (
            machine
            for machine in machines
            if (machine.criticality or "C") in ("A", "B") and results[machine.pk].band != "GOOD"
        ),
        key=lambda machine: (machine.criticality, results[machine.pk].score, machine.code),
    )
    items = []
    for machine in watched[: base.LIMIT]:
        result = results[machine.pk]
        item = _item(
            machine.pk,
            "asset",
            machine.code,
            machine.name,
            _("Santé %(score)s · criticité %(criticality)s")
            % {"score": result.score, "criticality": machine.criticality},
            state=result.band,
            color=BAND_COLORS[result.band],
        )
        item["state_label"] = str(labels[result.band])
        items.append(item)
    counts = {band: 0 for band in BAND_COLORS}
    for result in results.values():
        counts[result.band] += 1
    values = [
        base._value("critical", _("À traiter"), counts["CRITICAL"]),
        base._value("watch", _("À surveiller"), counts["WATCH"]),
        base._value("good", _("Bon état"), counts["GOOD"]),
    ]
    return base._result("machine_health", len(watched), items, values)


SHORT_RUL_DAYS = 30
PREDICTIVE_COLORS = {"REACHED": "#dc2626", "RUL": "#d97706", "ANOMALY": "#7c3aed"}


def predictive(user, filters) -> dict:
    """Prédictif (lot 29.1) : machines dont un point est en anomalie ou atteindra son seuil
    d'alarme sous 30 jours (ou l'a atteint), la durée la plus courte d'abord."""
    from collections import defaultdict

    from apps.assets.models import Asset, NodeType
    from apps.monitoring.models import MlModel, ModelType, Prediction

    site_ids = base._site_ids(user, VIEW_HEALTH, filters)
    live = {"point__site_id__in": site_ids, "point__is_active": True, "point__deleted_at": None}
    watched = defaultdict(lambda: {"anomalies": [], "rul": None})
    anomalous = 0
    for model in MlModel.objects.filter(
        model_type=ModelType.ISOLATION_FOREST, metrics__status="ANOMALY", **live
    ).select_related("point__asset"):
        watched[model.point.asset.path[:32]]["anomalies"].append(model.point.code)
        anomalous += 1
    short = 0
    for prediction in (
        Prediction.objects.filter(model__model_type=ModelType.RUL, **live)
        .select_related("point__asset")
        .order_by("point_id", "-day")
        .distinct("point_id")
    ):
        status = (prediction.details or {}).get("status")
        days = prediction.rul_days
        if status == "REACHED" or (
            status == "ESTIMATED" and days is not None and days <= SHORT_RUL_DAYS
        ):
            short += 1
            entry = watched[prediction.point.asset.path[:32]]
            days = days or 0
            if entry["rul"] is None or days < entry["rul"][1]:
                entry["rul"] = (prediction.point.code, days, status)
    keys = flt.machine_keys(filters)
    if keys is not None:
        watched = {key: entry for key, entry in watched.items() if key in keys}
    machines = {
        machine.path[:32]: machine
        for machine in Asset.objects.filter(
            node_type=NodeType.MACHINE, site_id__in=site_ids
        ).exclude(status="DECOMMISSIONED")
        if machine.path[:32] in watched
    }

    def rank(key):
        rul = watched[key]["rul"]
        return (rul[1] if rul else math.inf, machines[key].code)

    items = []
    ordered = sorted((key for key in watched if key in machines), key=rank)
    for key in ordered[: base.LIMIT]:
        machine, entry = machines[key], watched[key]
        if entry["rul"] is not None:
            code, days, status = entry["rul"]
            state = "REACHED" if status == "REACHED" else "RUL"
            detail = (
                _("%(code)s : seuil d'alarme atteint") % {"code": code}
                if state == "REACHED"
                else _("%(code)s : seuil d'alarme dans ≈ %(days)s j")
                % {"code": code, "days": round(days)}
            )
        else:
            state = "ANOMALY"
            detail = _("Anomalie : %(codes)s") % {"codes": ", ".join(sorted(entry["anomalies"]))}
        item = _item(
            machine.pk,
            "asset",
            machine.code,
            machine.name,
            detail,
            state=state,
            color=PREDICTIVE_COLORS[state],
        )
        item["state_label"] = str(
            {"REACHED": _("Seuil atteint"), "RUL": _("Seuil proche"), "ANOMALY": _("Anomalie")}[
                state
            ]
        )
        items.append(item)
    values = [
        base._value("anomalies", _("Points en anomalie"), anomalous),
        base._value("short_rul", _("Seuil d'alarme sous 30 j"), short),
    ]
    return base._result("predictive", len(ordered), items, values)
