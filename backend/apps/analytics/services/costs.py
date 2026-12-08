"""Règle 3 (SPEC, E34) : les coûts remontent dans la hiérarchie composant → machine → ligne →
site. Calcul à la demande par préfixe de chemin, à partir des montants enregistrés sur l'OT
(lot 6.1) ; la perte de production est toujours tenue à part.

Un OT compte dans le mois de sa fin réelle, à défaut de son début réel, à défaut de sa création ;
les OT annulés comptent (le travail fait a coûté), pas les brouillons."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from django.db.models import Count, Sum
from django.db.models.functions import Coalesce, TruncMonth
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics.services.scope import Scope, root_key, work_orders
from apps.assets.models import Asset
from apps.common.tree import SEPARATOR
from apps.locations.models import Location, LocationType
from apps.work.models import BaseState

THOUSANDTH = Decimal("0.001")
FIELDS = {
    "labor_cost": "labor",
    "parts_cost": "parts",
    "service_cost": "services",
    "total_cost": "total",
    "production_loss": "production_loss",
}


def _money(value) -> Decimal:
    return (value or Decimal(0)).quantize(THOUSANDTH)


def costed_work_orders(scope: Scope):
    """OT du périmètre dont la date de coût tombe dans la période."""
    return (
        work_orders(scope)
        .exclude(base_state=BaseState.DRAFT)
        .annotate(cost_date=Coalesce("actual_end", "actual_start", "created_at"))
        .filter(cost_date__gte=scope.start, cost_date__lt=scope.end)
    )


def _sums() -> dict:
    return {field: Sum(field) for field in FIELDS}


def totals(scope: Scope) -> dict:
    row = costed_work_orders(scope).aggregate(**_sums(), work_orders=Count("id"))
    return {
        **{key: _money(row[field]) for field, key in FIELDS.items()},
        "work_orders": row["work_orders"],
    }


def months(scope: Scope) -> list[date]:
    """Premiers jours des mois (heure du site) qui touchent la période."""
    current = scope.start.astimezone(scope.tz).date().replace(day=1)
    rows = []
    while datetime.combine(current, time.min, tzinfo=scope.tz) < scope.end:
        rows.append(current)
        current = (current + timedelta(days=32)).replace(day=1)
    return rows


def by_month(scope: Scope) -> list[dict]:
    rows = (
        costed_work_orders(scope)
        .annotate(month=TruncMonth("cost_date", tzinfo=scope.tz))
        .values("month")
        .annotate(**_sums())
    )
    found = {row["month"].astimezone(scope.tz).date(): row for row in rows}
    result = []
    for month in months(scope):
        row = found.get(month, {})
        result.append(
            {"month": month, **{key: _money(row.get(field)) for field, key in FIELDS.items()}}
        )
    return result


def _line_of(path: str | None, lines: dict[str, Location]) -> Location | None:
    """Ligne (emplacement de type Ligne) qui contient l'emplacement de ce chemin, ou lui-même."""
    if not path:
        return None
    for segment in reversed(path.split(SEPARATOR)):
        if segment in lines:
            return lines[segment]
    return None


def breakdown(scope: Scope, by: Literal["line", "machine"] = "line") -> list[dict]:
    """Totaux par ligne (OT des machines installées dessous et OT posés dessous ; « Hors ligne »
    sinon) ou par machine (OT de la machine et de ses composants)."""
    rows = list(
        costed_work_orders(scope).values(
            "asset__path", "location__path", "total_cost", "production_loss"
        )
    )
    keys = {root_key(row["asset__path"]) for row in rows if row["asset__path"]}
    machines = {
        machine.pk.hex: machine
        for machine in Asset.all_objects.filter(pk__in=[UUID(key) for key in keys]).select_related(
            "location"
        )
    }
    groups: dict = {}

    def add(group, row):
        entry = groups.setdefault(
            group, {"total": Decimal(0), "production_loss": Decimal(0), "work_orders": 0}
        )
        entry["total"] += row["total_cost"] or Decimal(0)
        entry["production_loss"] += row["production_loss"] or Decimal(0)
        entry["work_orders"] += 1

    if by == "machine":
        for row in rows:
            if row["asset__path"]:
                machine = machines.get(root_key(row["asset__path"]))
                if machine is not None:
                    add(machine, row)
    else:
        lines = {
            line.pk.hex: line
            for line in Location.all_objects.filter(
                site_id__in=scope.site_ids, location_type=LocationType.LINE
            )
        }
        for row in rows:
            if row["asset__path"]:
                machine = machines.get(root_key(row["asset__path"]))
                path = machine.location.path if machine and machine.location_id else None
            else:
                path = row["location__path"]
            add(_line_of(path, lines), row)

    result = [
        {
            "id": None if node is None else node.pk,
            "code": "" if node is None else node.code,
            "name": _("Hors ligne") if node is None else node.name,
            "total": _money(entry["total"]),
            "production_loss": _money(entry["production_loss"]),
            "work_orders": entry["work_orders"],
        }
        for node, entry in groups.items()
    ]
    result.sort(key=lambda row: (-row["total"], row["code"]))
    return result


def replacement_ratio(machine: Asset, *, now: datetime | None = None) -> float | None:
    """Coûts des 12 derniers mois (machine et composants) ÷ valeur de remplacement."""
    if not machine.replacement_value:
        return None
    now = now or timezone.now()
    scope = Scope(
        site_ids=(machine.site_id,), start=now - timedelta(days=365), end=now, asset=machine
    )
    return round(float(totals(scope)["total"] / Decimal(str(machine.replacement_value))), 4)


def by_machine(scope: Scope, *, with_labor: bool = True) -> list[dict]:
    """Coûts de **tous** les OT de la période par machine (racine), descendants compris
    (lot 25, rapport « Coûts par machine » et carte de chaleur) ; sans le droit de voir la
    main-d'œuvre, celle-ci vaut None et le total se limite aux pièces et à la sous-traitance."""
    from uuid import UUID

    from apps.analytics.services.scope import root_key
    from apps.assets.models import Asset

    totals: dict = {}
    for row in (
        costed_work_orders(scope)
        .filter(asset__isnull=False)
        .values("asset__path", "labor_cost", "parts_cost", "service_cost", "total_cost")
    ):
        key = root_key(row["asset__path"])
        entry = totals.setdefault(
            key, {"labor": Decimal(0), "parts": Decimal(0), "services": Decimal(0), "orders": 0}
        )
        entry["labor"] += row["labor_cost"] or 0
        entry["parts"] += row["parts_cost"] or 0
        entry["services"] += row["service_cost"] or 0
        entry["orders"] += 1
    names = {
        asset.pk.hex: asset
        for asset in Asset.all_objects.filter(pk__in=[UUID(key) for key in totals]).only(
            "code", "name"
        )
    }
    rows = []
    for key, entry in totals.items():
        if key not in names:
            continue
        rest = entry["parts"] + entry["services"]
        rows.append(
            {
                "key": key,
                "asset_id": names[key].pk,
                "code": names[key].code,
                "name": names[key].name,
                "work_orders": entry["orders"],
                "labor": _money(entry["labor"]) if with_labor else None,
                "parts": _money(entry["parts"]),
                "services": _money(entry["services"]),
                "total": _money(rest + entry["labor"] if with_labor else rest),
            }
        )
    rows.sort(key=lambda row: (-row["total"], row["code"]))
    return rows
