"""Cartes (lot 25.3, SPEC 4.2 et 4.3, E80).

- Carte des sites : sites lisibles, machines, machines en panne (statut), OT ouverts (hors
  brouillons), disponibilité des 30 derniers jours (calcul des KPI).
- Carte de chaleur d'un plan : une machine appartient à la zone dont le polygone contient sa
  **position actuelle** ; pannes = définition des KPI ; coûts des OT des machines, sans la
  main-d'œuvre pour qui ne la voit pas (E56)."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.utils import timezone

from apps.analytics.services import costs, reliability
from apps.analytics.services.scope import Scope, failures, labor_visible, root_key
from apps.assets.models import Asset, AssetPosition, AssetStatus, NodeType
from apps.core.rbac import writable_sites
from apps.work.models import BaseState, WorkOrder
from apps.work.models.workflow import OPEN_STATES

READ = "work.view_workorder"
AVAILABILITY_DAYS = 30
QUANT = Decimal("0.001")


def _zone(site) -> ZoneInfo:
    return ZoneInfo(getattr(site, "timezone", "") or "Africa/Tunis")


def sites_map(user) -> list[dict]:
    now = timezone.now()
    rows = []
    for site in writable_sites(user, READ).order_by("code"):
        machines = Asset.objects.filter(site=site, node_type=NodeType.MACHINE).exclude(
            status=AssetStatus.DECOMMISSIONED
        )
        scope = Scope(
            site_ids=(site.pk,),
            start=now - timedelta(days=AVAILABILITY_DAYS),
            end=now,
            tz=_zone(site),
        )
        rows.append(
            {
                "id": site.pk,
                "code": site.code,
                "name": site.name,
                "latitude": site.latitude,
                "longitude": site.longitude,
                "machines": machines.count(),
                "machines_down": machines.filter(status=AssetStatus.BROKEN_DOWN).count(),
                "open_work_orders": WorkOrder.objects.filter(site=site, base_state__in=OPEN_STATES)
                .exclude(base_state=BaseState.DRAFT)
                .count(),
                "availability": reliability.metrics(scope)["availability"],
            }
        )
    return rows


def _inside(x: float, y: float, polygon) -> bool:
    """Lancer de rayon (bords compris de façon arbitraire mais stable)."""
    inside = False
    points = [(float(px), float(py)) for px, py in polygon]
    j = len(points) - 1
    for i, (xi, yi) in enumerate(points):
        xj, yj = points[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            inside = not inside
        j = i
    return inside


def _valid(polygon) -> bool:
    try:
        return len(polygon) >= 3 and all(len(point) == 2 for point in polygon)
    except TypeError:
        return False


def heatmap(plan, user, *, metric: str, start: date, end: date) -> dict:
    tz = _zone(plan.site)
    scope = Scope(
        site_ids=(plan.site_id,),
        start=datetime.combine(start, time.min, tzinfo=tz),
        end=datetime.combine(end + timedelta(days=1), time.min, tzinfo=tz),
        tz=tz,
    )
    zones = [zone for zone in plan.zones.all().order_by("name") if _valid(zone.polygon)]
    machines_of: dict = {zone.pk: [] for zone in zones}
    for position in AssetPosition.objects.filter(
        floor_plan=plan, valid_to__isnull=True
    ).select_related("asset"):
        for zone in zones:
            if _inside(float(position.x_m), float(position.y_m), zone.polygon):
                machines_of[zone.pk].append(root_key(position.asset.path))
                break
    with_labor = labor_visible(user, scope)
    per_machine: dict = {}
    if metric == "failures":
        for path in failures(scope).values_list("asset__path", flat=True):
            key = root_key(path)
            per_machine[key] = per_machine.get(key, Decimal(0)) + 1
    else:
        for row in costs.by_machine(scope, with_labor=with_labor):
            per_machine[row["key"]] = row["total"]
    values = {
        zone.pk: sum((per_machine.get(key, Decimal(0)) for key in machines_of[zone.pk]), Decimal(0))
        for zone in zones
    }
    peak = max(values.values(), default=Decimal(0))
    return {
        "metric": metric,
        "from": start,
        "to": end,
        "labor_included": metric == "costs" and with_labor,
        "zones": [
            {
                "zone": zone.pk,
                "name": zone.name,
                "machines": len(machines_of[zone.pk]),
                "value": values[zone.pk].quantize(QUANT),
                "intensity": (values[zone.pk] / peak).quantize(QUANT) if peak else Decimal("0.000"),
            }
            for zone in zones
        ],
    }
