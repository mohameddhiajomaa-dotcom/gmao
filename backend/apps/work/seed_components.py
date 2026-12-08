"""Remplacements de composants de démonstration (lot 12.1, règle 5, E44).

Deux remplacements faits par le service, sur des composants dont la pièce de remplacement est en
stock au magasin principal du site : d'abord sur les OT en cours, sinon sur un OT correctif créé
pour l'occasion et passé en cours. Motifs « Usure » puis « Casse ». Aucun e-mail."""

from django.db import transaction

from apps.assets.models import Asset, AssetStatus, MountingHistory, NodeType
from apps.core.models import LookupValue, Organisation, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import ItemStock, StockPolicy
from apps.work.models import BaseState, WorkOrder, WorkOrderStatus
from apps.work.services import components, orders, workflow

REASONS = ("USURE", "CASSE")
WANTED = len(REASONS)


def _summary(org) -> str:
    count = MountingHistory.objects.filter(
        machine__site__organisation=org, mount_work_order__isnull=False
    ).count()
    return f"composants : {count} remplacements"


def _in_stock(node: Asset) -> bool:
    item = node.spare_item
    if item is None or item.stock_policy != StockPolicy.STOCKED:
        return False
    line = ItemStock.objects.filter(
        item=item, warehouse__site_id=node.site_id, warehouse__is_default=True
    ).first()
    return line is not None and line.qty_available >= 1


def _candidates(org):
    """(OT en cours, composant) : composants des machines des OT en cours, pièce en stock."""
    pairs = []
    running = (
        WorkOrder.objects.filter(
            organisation=org,
            base_state=BaseState.IN_PROGRESS,
            asset__isnull=False,
            deleted_at__isnull=True,
        )
        .select_related("asset", "site")
        .order_by("code")
    )
    for work_order in running:
        for node in components.replaceable_components(work_order):
            if _in_stock(node):
                pairs.append((work_order, node))
    return pairs


def _new_order(org, manager, used: set) -> list:
    """OT correctif sur une machine dont un composant a sa pièce en stock, passé en cours."""
    nodes = (
        Asset.objects.filter(
            site__organisation=org,
            node_type=NodeType.COMPONENT,
            spare_item__isnull=False,
            deleted_at__isnull=True,
        )
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .exclude(pk__in=used)
        .select_related("spare_item")
        .order_by("path")
    )
    node = next((row for row in nodes if _in_stock(row)), None)
    if node is None:
        return []
    corrective = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    work_order = orders.create_work_order(
        user=manager,
        title=f"Remplacement {node.name}",
        wo_type=corrective,
        asset=node,
    )
    for state in (BaseState.APPROVED, BaseState.IN_PROGRESS):
        target = WorkOrderStatus.objects.get(organisation=org, base_state=state)
        work_order = workflow.apply_transition(
            work_order, to_status=target, user=manager, comment=""
        )
    return [(work_order, node)]


@transaction.atomic
def seed_components(org: Organisation) -> str:
    """Idempotent : ne fait rien si l'organisation a déjà un historique de montage."""
    if MountingHistory.objects.filter(machine__site__organisation=org).exists():
        return _summary(org)
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    if manager is None:
        return _summary(org)
    reasons = [
        LookupValue.objects.get(organisation=org, domain="removal_reason", code=code)
        for code in REASONS
    ]
    seen: set = set()
    replaced = 0
    with suppressed():
        pairs = _candidates(org)
        while replaced < WANTED:
            pair = next(((wo, node) for wo, node in pairs if node.pk not in seen), None)
            if pair is None:
                pairs = _new_order(org, manager, seen)
                if not pairs:
                    break
                continue
            work_order, node = pair
            seen.add(node.pk)
            if not _in_stock(node):  # la pièce a pu être prise par le remplacement précédent
                continue
            components.replace_component(
                work_order,
                user=manager,
                component=node,
                removal_reason=reasons[replaced],
                removal_comment="Jeu de démonstration",
            )
            replaced += 1
    return _summary(org)
