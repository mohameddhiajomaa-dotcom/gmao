"""Bloc 1.2 : historique des pannes et défaillances, Pareto par mode, taux de classement.

Défaillance (E34, E55) : correctif clôturé avec codes **ou à classer** (classe connue). Les
analyses ne lisent que les modes standard (niveau Problème) ; les défaillances « à classer » font
une barre à part et un taux de classement montre ce qui reste à faire."""

from decimal import Decimal
from uuid import UUID

from django.db.models import F
from django.db.models.functions import Coalesce
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from apps.analytics.services.reliability import _clipped_hours, _stop_end
from apps.analytics.services.scope import Scope, failures, root_key, work_orders
from apps.assets.models import Asset, AssetStatus
from apps.work.models import BaseState


def _label(code) -> str:
    return code.label_for(get_language()) if code is not None else ""


def _lookup_label(value) -> str:
    """Libellé d'une valeur de liste (symptôme) dans la langue de l'utilisateur."""
    if value is None:
        return ""
    english = (get_language() or "fr").startswith("en")
    return value.label_en if english and value.label_en else value.label_fr


def _hours(order, scope: Scope) -> float:
    if order.downtime_start is None:
        return 0.0
    end = _stop_end(order.downtime_end, order.actual_end, order.base_state, scope)
    return round(_clipped_hours(order.downtime_start, end, scope), 2)


def history(scope: Scope) -> list[dict]:
    """Correctifs non annulés de la période (ouverts compris), du plus récent au plus ancien."""
    rows = (
        work_orders(scope)
        .filter(wo_type__system_category="CORRECTIVE")
        .exclude(base_state=BaseState.CANCELLED)
        .annotate(occurred_at=Coalesce("downtime_start", "actual_start", "created_at"))
        .filter(occurred_at__gte=scope.start, occurred_at__lt=scope.end)
        .select_related(
            "asset",
            "location",
            "symptom",
            "failure_problem",
            "failure_cause",
            "failure_remedy",
            "failed_component",
        )
        .order_by(F("occurred_at").desc(), "code")
    )
    result = []
    for order in rows:
        target = order.asset or order.location
        result.append(
            {
                "work_order": order.pk,
                "code": order.code,
                "title": order.title,
                "state": order.base_state,
                "occurred_at": order.occurred_at,
                "start": order.downtime_start,
                "end": order.downtime_end,
                "downtime_hours": _hours(order, scope),
                "target_code": target.code if target is not None else "",
                "symptom": _lookup_label(order.symptom),
                "mode": _label(order.failure_problem),
                "mode_code": order.failure_problem.code if order.failure_problem_id else "",
                "cause": _label(order.failure_cause),
                "remedy": _label(order.failure_remedy),
                "component_code": order.failed_component.code if order.failed_component_id else "",
                "to_classify": order.failure_to_classify,
                "observed": order.failure_observed,
                "production_loss": order.production_loss,
            }
        )
    return result


def pareto(scope: Scope) -> list[dict]:
    """Défaillances par mode (nombre, heures d'arrêt), triées ; « À classer » en dernier."""
    buckets: dict = {}
    for order in failures(scope).select_related("failure_problem"):
        if order.failure_to_classify or order.failure_problem_id is None:
            key, code, label, pending = "__pending__", "", _("À classer"), True
        else:
            key = order.failure_problem_id
            code, label, pending = order.failure_problem.code, _label(order.failure_problem), False
        entry = buckets.setdefault(
            key,
            {
                "mode": label,
                "code": code,
                "count": 0,
                "downtime_hours": 0.0,
                "to_classify": pending,
            },
        )
        entry["count"] += 1
        entry["downtime_hours"] = round(entry["downtime_hours"] + _hours(order, scope), 2)
    return sorted(
        buckets.values(),
        key=lambda row: (row["to_classify"], -row["count"], -row["downtime_hours"], row["code"]),
    )


def classified_rate(scope: Scope) -> float | None:
    """Part des défaillances rattachées à un mode standard, en %, ou None sans défaillance."""
    rows = list(failures(scope).values_list("failure_to_classify", "failure_problem_id"))
    if not rows:
        return None
    classified = sum(1 for pending, mode in rows if not pending and mode is not None)
    return round(classified * 100 / len(rows), 1)


# Lot 22.2 (E77) : Pareto par machine et par coût, avec le pourcentage cumulé.

THOUSANDTH = Decimal("0.001")


def _by_machine(scope: Scope) -> dict:
    """Pannes regroupées par machine (pannes de la machine et de ses composants)."""
    rows = failures(scope).values(
        "asset__path",
        "downtime_start",
        "downtime_end",
        "actual_end",
        "base_state",
        "total_cost",
        "labor_cost",
    )
    groups: dict = {}
    for row in rows:
        hours = 0.0
        if row["downtime_start"] is not None:
            end = _stop_end(row["downtime_end"], row["actual_end"], row["base_state"], scope)
            hours = _clipped_hours(row["downtime_start"], end, scope)
        entry = groups.setdefault(
            root_key(row["asset__path"]),
            {"count": 0, "hours": 0.0, "cost": Decimal(0), "labor": Decimal(0)},
        )
        entry["count"] += 1
        entry["hours"] += hours
        entry["cost"] += row["total_cost"] or Decimal(0)
        entry["labor"] += row["labor_cost"] or Decimal(0)
    found = Asset.all_objects.filter(pk__in=[UUID(key) for key in groups]).only(
        "code", "name", "status"
    )
    machines = {
        asset.pk.hex: asset for asset in found if asset.status != AssetStatus.DECOMMISSIONED
    }
    return {key: (machines[key], entry) for key, entry in groups.items() if key in machines}


def _cumulate(rows: list[dict], key: str) -> list[dict]:
    total = sum((Decimal(str(row[key])) for row in rows), Decimal(0))
    running = Decimal(0)
    for row in rows:
        running += Decimal(str(row[key]))
        row["cumulative_percent"] = float(round(running * 100 / total, 1)) if total else 0.0
    return rows


def pareto_by_machine(scope: Scope) -> list[dict]:
    """Pannes par machine (nombre, heures d'arrêt), décroissant, avec le % cumulé du nombre."""
    rows = [
        {
            "asset_id": machine.pk,
            "code": machine.code,
            "name": machine.name,
            "count": entry["count"],
            "downtime_hours": round(entry["hours"], 1),
        }
        for machine, entry in _by_machine(scope).values()
    ]
    rows.sort(key=lambda row: (-row["count"], -row["downtime_hours"], row["code"]))
    return _cumulate(rows, "count")


def pareto_by_cost(scope: Scope, *, with_labor: bool) -> list[dict]:
    """Coût des pannes par machine, décroissant, avec le % cumulé ; sans le droit de voir la
    main-d'œuvre (E56), coût hors main-d'œuvre."""
    rows = []
    for machine, entry in _by_machine(scope).values():
        cost = entry["cost"] if with_labor else entry["cost"] - entry["labor"]
        rows.append(
            {
                "asset_id": machine.pk,
                "code": machine.code,
                "name": machine.name,
                "cost": cost.quantize(THOUSANDTH),
                "count": entry["count"],
            }
        )
    rows.sort(key=lambda row: (-row["cost"], -row["count"], row["code"]))
    return _cumulate(rows, "cost")
