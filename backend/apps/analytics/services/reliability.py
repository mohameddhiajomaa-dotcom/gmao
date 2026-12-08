"""Fiabilité (SPEC 14, conception § 18, E34) : défaillances, temps de fonctionnement, MTBF,
MTTR, disponibilité, perte de production, délai de prise en charge des DI.

Disponibilité = temps de fonctionnement ÷ (temps de fonctionnement + arrêts des défaillances),
égale à MTBF ÷ (MTBF + MTTR) puisque les deux se divisent par le même nombre de défaillances."""

from datetime import datetime, time
from decimal import Decimal
from uuid import UUID

from django.db.models import Q, Sum

from apps.analytics.services.scope import (
    Scope,
    failures,
    machines,
    root_key,
    work_orders,
    work_requests,
)
from apps.assets.models import Asset
from apps.work.models import OPEN_STATES, BaseState, WorkOrder

HOURS_PER_SHIFT = 1760  # un poste : 8 h × 220 jours
SECONDS_PER_YEAR = 365 * 86400
THOUSANDTH = Decimal("0.001")


def annual_hours(machine: Asset) -> int:
    """Heures de fonctionnement par an : saisies, sinon postes par jour × 1 760 h, sinon 1 760 h."""
    if machine.annual_operating_hours:
        return machine.annual_operating_hours
    if machine.shifts_per_day:
        return machine.shifts_per_day * HOURS_PER_SHIFT
    return HOURS_PER_SHIFT


def _stop_end(downtime_end, actual_end, base_state, scope: Scope):
    """Fin d'un arrêt : saisie ; sinon la fin de l'OT s'il est fini ; sinon il dure encore."""
    if downtime_end is not None:
        return downtime_end
    if base_state not in OPEN_STATES and actual_end is not None:
        return actual_end
    return scope.end


def _clipped_hours(start, end, scope: Scope) -> float:
    start = max(start, scope.start)
    end = min(end, scope.end)
    return max((end - start).total_seconds(), 0) / 3600


def _in_service_hours(machine: Asset, scope: Scope) -> float:
    start = scope.start
    if machine.commissioning_date is not None:
        commissioned = datetime.combine(machine.commissioning_date, time.min, tzinfo=scope.tz)
        start = max(start, commissioned)
    seconds = max((scope.end - start).total_seconds(), 0)
    return annual_hours(machine) * seconds / SECONDS_PER_YEAR


def _stops_by_machine(scope: Scope) -> dict[str, float]:
    """Heures d'arrêt de tous les OT non annulés, rognées à la période, par machine."""
    rows = (
        WorkOrder.objects.filter(
            site_id__in=scope.site_ids,
            asset__isnull=False,
            production_stopped=True,
            downtime_start__lt=scope.end,
        )
        .filter(Q(downtime_end__isnull=True) | Q(downtime_end__gt=scope.start))
        .exclude(base_state=BaseState.CANCELLED)
        .values_list("asset__path", "downtime_start", "downtime_end", "actual_end", "base_state")
    )
    stops: dict[str, float] = {}
    for path, start, end, actual_end, state in rows:
        hours = _clipped_hours(start, _stop_end(end, actual_end, state, scope), scope)
        stops[root_key(path)] = stops.get(root_key(path), 0.0) + hours
    return stops


def _failure_rows(scope: Scope) -> list[dict]:
    rows = failures(scope).values(
        "asset__path",
        "downtime_start",
        "downtime_end",
        "actual_end",
        "base_state",
        "production_loss",
        "total_cost",
        "labor_cost",
    )
    result = []
    for row in rows:
        hours = 0.0
        if row["downtime_start"] is not None:
            end = _stop_end(row["downtime_end"], row["actual_end"], row["base_state"], scope)
            hours = _clipped_hours(row["downtime_start"], end, scope)
        result.append({**row, "machine_key": root_key(row["asset__path"]), "hours": hours})
    return result


def _classified_rate(scope: Scope) -> float | None:
    from apps.analytics.services.failure_analysis import classified_rate

    return classified_rate(scope)


def _round(value: float | None, digits: int = 1) -> float | None:
    return None if value is None else round(value, digits)


def metrics(scope: Scope) -> dict:
    machine_rows = list(machines(scope))
    stops = _stops_by_machine(scope)
    operating = sum(
        max(_in_service_hours(machine, scope) - stops.get(machine.pk.hex, 0.0), 0.0)
        for machine in machine_rows
    )
    failure_rows = _failure_rows(scope)
    count = len(failure_rows)
    downtime = sum(row["hours"] for row in failure_rows)
    availability = None
    if machine_rows and operating + downtime > 0:
        availability = operating / (operating + downtime)

    loss = (
        work_orders(scope)
        .exclude(base_state=BaseState.CANCELLED)
        .filter(downtime_start__gte=scope.start, downtime_start__lt=scope.end)
        .aggregate(total=Sum("production_loss"))["total"]
    )
    delays = [
        (triaged - requested).total_seconds() / 3600
        for requested, triaged in work_requests(scope)
        .filter(requested_at__gte=scope.start, requested_at__lt=scope.end, triaged_at__isnull=False)
        .values_list("requested_at", "triaged_at")
    ]
    return {
        "machines": len(machine_rows),
        "failures": count,
        "operating_hours": round(operating, 1),
        "downtime_hours": round(downtime, 1),
        "mtbf_hours": _round(operating / count if count else None),
        "mttr_hours": _round(downtime / count if count else None),
        "availability": _round(availability, 4),
        "production_loss": (loss or Decimal(0)).quantize(THOUSANDTH),
        "request_response_hours": _round(sum(delays) / len(delays) if delays else None),
        # Bloc 1.2 : part des défaillances rattachées à un mode standard.
        "classified_rate": _classified_rate(scope),
    }


def _fmea_by_machine(keys) -> dict:
    """Plus forte criticité AMDEC (lignes des AMDEC non archivées de la machine et de ses
    composants) et AMDEC de la machine elle-même (validée, sinon brouillon), par machine."""
    from apps.reliability.models import FmeaLine, FmeaStatus

    live = (FmeaStatus.DRAFT, FmeaStatus.VALIDATED)
    result: dict = {}
    rows = FmeaLine.objects.filter(
        fmea__status__in=live,
        fmea__deleted_at__isnull=True,
        fmea__asset__isnull=False,
        criticality__isnull=False,
    ).values_list(
        "fmea__asset__path", "criticality", "fmea_id", "fmea__asset__node_type", "fmea__status"
    )
    for path, criticality, fmea_id, node_type, status in rows:
        key = root_key(path)
        if key not in keys:
            continue
        entry = result.setdefault(key, {"max": None, "fmea": None, "validated": False})
        entry["max"] = criticality if entry["max"] is None else max(entry["max"], criticality)
        if node_type == "MACHINE" and (entry["fmea"] is None or status == FmeaStatus.VALIDATED):
            if not entry["validated"]:
                entry["fmea"] = fmea_id
                entry["validated"] = status == FmeaStatus.VALIDATED
    return result


SORTS = {
    "failures": lambda row: (-row["failures"], -row["downtime_hours"], row["code"]),
    "downtime": lambda row: (-row["downtime_hours"], -row["failures"], row["code"]),
    "cost": lambda row: (-row["cost"], -row["failures"], row["code"]),
}


def top_assets(
    scope: Scope, limit: int = 10, *, by: str = "failures", with_labor: bool = True
) -> list[dict]:
    """Machines du périmètre classées par nombre de défaillances (défaut), heures d'arrêt ou coût
    des pannes ; avec la classe de criticité et la plus forte criticité AMDEC (lot 22.2)."""
    totals: dict[str, dict] = {}
    for row in _failure_rows(scope):
        entry = totals.setdefault(
            row["machine_key"],
            {"failures": 0, "hours": 0.0, "loss": Decimal(0), "cost": Decimal(0)},
        )
        entry["failures"] += 1
        entry["hours"] += row["hours"]
        entry["loss"] += row["production_loss"] or Decimal(0)
        cost = row["total_cost"] or Decimal(0)
        if not with_labor:
            cost -= row["labor_cost"] or Decimal(0)
        entry["cost"] += cost
    found = Asset.all_objects.filter(pk__in=[UUID(key) for key in totals]).only(
        "code", "name", "criticality"
    )
    names = {asset.pk.hex: asset for asset in found}
    fmea = _fmea_by_machine(set(names))
    rows = [
        {
            "asset_id": names[key].pk,
            "code": names[key].code,
            "name": names[key].name,
            "failures": entry["failures"],
            "downtime_hours": round(entry["hours"], 1),
            "production_loss": entry["loss"].quantize(THOUSANDTH),
            "cost": entry["cost"].quantize(THOUSANDTH),
            "criticality": names[key].criticality or None,
            "fmea_max_criticality": fmea.get(key, {}).get("max"),
            "fmea": fmea.get(key, {}).get("fmea"),
        }
        for key, entry in totals.items()
        if key in names
    ]
    rows.sort(key=SORTS.get(by, SORTS["failures"]))
    return rows[:limit]


def by_component_type(scope: Scope) -> list[dict]:
    """MTBF par type de composant, toutes machines confondues (lot 22.2, E77) : temps de
    fonctionnement = celui de la machine de chaque composant du type (en service moins les
    arrêts) ; défaillances = pannes dont le composant défaillant est de ce type."""
    from apps.assets.models import AssetClass, AssetStatus, NodeType

    stops = _stops_by_machine(scope)
    operating = {
        machine.pk.hex: max(_in_service_hours(machine, scope) - stops.get(machine.pk.hex, 0.0), 0.0)
        for machine in machines(scope)
    }
    groups: dict = {}

    def group(class_id):
        return groups.setdefault(
            class_id, {"components": 0, "operating": 0.0, "failures": 0, "downtime": 0.0}
        )

    components = (
        Asset.objects.filter(
            site_id__in=scope.site_ids,
            node_type=NodeType.COMPONENT,
            asset_class__isnull=False,
        )
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .values_list("path", "asset_class_id")
    )
    for path, class_id in components:
        key = root_key(path)
        if key in operating:
            entry = group(class_id)
            entry["components"] += 1
            entry["operating"] += operating[key]
    rows = (
        failures(scope)
        .filter(failed_component__asset_class__isnull=False)
        .values(
            "asset__path",
            "failed_component__asset_class_id",
            "downtime_start",
            "downtime_end",
            "actual_end",
            "base_state",
        )
    )
    for row in rows:
        if root_key(row["asset__path"]) not in operating:
            continue
        hours = 0.0
        if row["downtime_start"] is not None:
            end = _stop_end(row["downtime_end"], row["actual_end"], row["base_state"], scope)
            hours = _clipped_hours(row["downtime_start"], end, scope)
        entry = group(row["failed_component__asset_class_id"])
        entry["failures"] += 1
        entry["downtime"] += hours
    kinds = AssetClass.objects.filter(pk__in=list(groups)).only("code", "name").in_bulk()
    result = []
    for class_id, entry in groups.items():
        kind = kinds.get(class_id)
        if kind is None:
            continue
        count = entry["failures"]
        result.append(
            {
                "asset_class": class_id,
                "code": kind.code,
                "name": kind.name,
                "components": entry["components"],
                "failures": count,
                "operating_hours": round(entry["operating"], 1),
                "downtime_hours": round(entry["downtime"], 1),
                "mtbf_hours": _round(entry["operating"] / count) if count else None,
                "mttr_hours": _round(entry["downtime"] / count) if count else None,
            }
        )
    result.sort(
        key=lambda row: (
            -row["failures"],
            row["mtbf_hours"] if row["mtbf_hours"] is not None else float("inf"),
            row["code"],
        )
    )
    return result
