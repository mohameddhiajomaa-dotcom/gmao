"""Bloc 3.3 (E59) : centre de coût des machines de démonstration (compresseurs → Utilités,
les autres → Production), recopié sur leurs OT. Idempotent (drapeau)."""

from django.db import transaction
from django.db.models import Q

from apps.assets.models import Asset, NodeType
from apps.core.models import CostCenter, Organisation
from apps.work.models import WorkOrder

FLAG = "demo_machine_cost_centers"
UTILITY_FAMILIES = ("CMP",)


def _summary(org) -> str:
    machines = Asset.objects.filter(site__organisation=org, cost_center__isnull=False).count()
    orders = WorkOrder.objects.filter(organisation=org, cost_center__isnull=False).count()
    return f"centres de coût : {machines} machines, {orders} OT"


@transaction.atomic
def seed_cost_centers(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return _summary(org)
    centers = {
        (row.site_id, row.code): row.pk
        for row in CostCenter.objects.filter(
            site__organisation=org, code__in=("CC-PROD", "CC-UTIL")
        )
    }
    machines = Asset.objects.filter(
        site__organisation=org, node_type=NodeType.MACHINE, cost_center__isnull=True
    ).values_list("pk", "site_id", "asset_class__code", "path")
    by_center: dict = {}
    for pk, site_id, family, path in machines:
        code = "CC-UTIL" if family in UTILITY_FAMILIES else "CC-PROD"
        center = centers.get((site_id, code))
        if center is not None:
            by_center.setdefault(center, []).append((pk, path))
    for center, rows in by_center.items():
        Asset.objects.filter(pk__in=[pk for pk, _ in rows]).update(cost_center_id=center)
        # Identifiants d'abord : un UPDATE avec jointure devient une sous-requête que
        # PostgreSQL exécute en boucle imbriquée sur une base sans statistiques (tests).
        under = Q()
        for _, path in rows:
            under |= Q(path__startswith=path)
        asset_ids = list(Asset.objects.filter(under).values_list("pk", flat=True))
        WorkOrder.objects.filter(
            organisation=org, asset_id__in=asset_ids, cost_center__isnull=True
        ).update(cost_center_id=center)
    org.settings = {**(org.settings or {}), FLAG: True}
    org.save(update_fields=["settings"])
    return _summary(org)
