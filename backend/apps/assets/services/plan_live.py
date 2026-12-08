"""Données du plan d'usine (lot 19.1) : calques (positions, zones, points, magasins) et état en
direct des machines placées (statut, OT ouverts, OT en retard, santé — lot 28.2), fiche résumée
d'une machine."""

from collections import Counter

from django.db.models import Exists, OuterRef, Q
from django.db.models.functions import Substr
from django.utils import timezone
from django.utils.translation import get_language

from apps.assets.models import Asset, AssetPosition, AssetStatus, NodeType
from apps.locations.models import FloorPlan

ROOT_LENGTH = 32  # premier UUID du chemin : la machine racine
VIEW_HEALTH = "monitoring.view_measurementpoint"


def placed_positions(plan: FloorPlan):
    return (
        AssetPosition.objects.filter(
            floor_plan=plan, valid_to__isnull=True, asset__deleted_at__isnull=True
        )
        .select_related("asset", "asset__asset_class")
        .order_by("asset__code")
    )


def unplaced_machines(plan: FloorPlan):
    """Machines du bâtiment ou du niveau du plan qui n'ont pas de position ouverte."""
    location = plan.location
    return (
        Asset.objects.filter(
            site_id=plan.site_id,
            node_type=NodeType.MACHINE,
            location__path__startswith=location.path,
        )
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .exclude(Exists(AssetPosition.objects.filter(asset=OuterRef("pk"), valid_to__isnull=True)))
        .select_related("asset_class", "location")
        .order_by("code")
    )


def _work_order_counts(machine_ids, *, site_id) -> tuple[Counter, Counter]:
    from apps.work.models import OPEN_STATES, WorkOrder

    keys = {machine_id.hex: machine_id for machine_id in machine_ids}
    rows = (
        WorkOrder.objects.filter(site_id=site_id, base_state__in=OPEN_STATES, asset__isnull=False)
        .annotate(root=Substr("asset__path", 1, ROOT_LENGTH))
        .filter(root__in=list(keys))
        .values_list("root", "due_date")
    )
    now = timezone.now()
    open_counts, overdue = Counter(), Counter()
    for root, due in rows:
        open_counts[keys[root]] += 1
        if due is not None and due < now:
            overdue[keys[root]] += 1
    return open_counts, overdue


def _health(machines, *, user, site_id) -> dict | None:
    """Santé (score, bande) des machines placées, en un seul calcul groupé ; `None` pour qui ne
    lit pas la surveillance du site (lot 28, choix 6 : pas le demandeur)."""
    from apps.core.rbac import has_site_perm
    from apps.monitoring.services import health

    if user is None or not has_site_perm(user, VIEW_HEALTH, site_id):
        return None
    return {
        machine_id: {"score": result.score, "band": result.band}
        for machine_id, result in health.compute_many(machines).items()
    }


def live(
    plan: FloorPlan, *, user=None, family=None, criticality=None, status=None, overdue=None
) -> dict:
    positions = list(placed_positions(plan))
    ids = [row.asset_id for row in positions]
    open_counts, late = _work_order_counts(ids, site_id=plan.site_id)
    health = _health([row.asset for row in positions], user=user, site_id=plan.site_id)
    machines = []
    for row in positions:
        asset = row.asset
        item = {
            "id": asset.id,
            "status": asset.status,
            "family": asset.asset_class_id,
            "criticality": asset.criticality,
            "open_work_orders": open_counts[asset.id],
            "overdue_work_orders": late[asset.id],
            "health": health.get(asset.id) if health is not None else None,
        }
        if family and str(asset.asset_class_id) != str(family):
            continue
        if criticality and asset.criticality != criticality:
            continue
        if status and asset.status != status:
            continue
        if overdue and not item["overdue_work_orders"]:
            continue
        machines.append(item)
    return {"refreshed_at": timezone.now(), "machines": machines}


def summary(asset: Asset) -> dict:
    """Fiche résumée d'une machine sur le plan : statut, OT en cours, prochaine PM, points de
    consignation, position actuelle."""
    from apps.preventive.models import PMPlan, PMPlanStatus
    from apps.work.models import OPEN_STATES, WorkOrder

    from .positions import current_position

    orders = (
        WorkOrder.objects.filter(Q(asset__path__startswith=asset.path), base_state__in=OPEN_STATES)
        .select_related("status")
        .order_by("priority", "created_at")
    )
    next_pm = (
        PMPlan.objects.filter(asset=asset, status=PMPlanStatus.ACTIVE, next_due_date__isnull=False)
        .order_by("next_due_date")
        .first()
    )
    now = timezone.now()
    return {
        "asset": asset,
        "open_work_orders": [
            {
                "id": order.id,
                "code": order.code,
                "title": order.title,
                "priority": order.priority,
                "status_label": order.status.label_for(get_language()),
                "status_color": order.status.color,
                "overdue": bool(order.due_date and order.due_date < now),
            }
            for order in orders[:5]
        ],
        "open_count": orders.count(),
        "next_pm": (
            {
                "id": next_pm.id,
                "code": next_pm.code,
                "name": next_pm.name,
                "due_date": next_pm.next_due_date,
            }
            if next_pm
            else None
        ),
        "isolation_points": _isolation_points(asset),
        "position": current_position(asset),
    }


def _isolation_points(asset: Asset) -> list:
    """Points de consignation de la fiche sécurité (bloc 3.1), avec leur point du plan."""
    from apps.work.models import MachineIsolationPoint

    rows = MachineIsolationPoint.objects.filter(profile__asset=asset).select_related("safety_point")
    points = list(rows.order_by("sequence"))
    for point in points:
        if point.safety_point_id and point.safety_point.deleted_at is not None:
            point.safety_point_id, point.safety_point = None, None
    return points
