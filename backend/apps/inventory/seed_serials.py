"""Lot 20.1 (E74) : rotables de démonstration.

Six articles réparables vitaux, pièces de remplacement de composants (moteurs, réducteur
planétaire, variateurs, pompe), passent au suivi par n° de série (reprise du stock s'il y en a) ;
l'unité montée de chaque composant concerné est déclarée (n° déterministe, usage cumulé
cohérent avec les compteurs) ; deux moteurs neufs et un variateur neuf entrent en stock avec leurs
n° ; sur un OT en cours, un composant sérialisé est remplacé et l'unité déposée part « à
réparer » (le lot 20.2 en fait une réparation). Rejouable : rien n'est refait."""

import random
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, MountingHistory, NodeType
from apps.assets.services import serial_mounting
from apps.core.models import LookupValue, Organisation, User
from apps.inventory.models import Item, SerialState, SerialUnit, Tracking, Warehouse
from apps.inventory.services import serials, stock

# (code article, préfixe des n°) : moteurs 15 et 30 kW, réducteur planétaire du robot,
# variateurs 22 et 37 kW, pompe à engrenages.
SERIAL_ITEMS = (
    ("ELE-MOT-00008", "MT15"),
    ("ELE-MOT-00010", "MT30"),
    ("MEC-RED-00003", "RP01"),
    ("ELN-VAR-00006", "VF22"),
    ("ELN-VAR-00007", "VF37"),
    ("HYD-POM-00002", "PE16"),
)
# Entrées de pièces neuves : (code article, magasin, n°).
NEW_UNITS = (
    ("ELE-MOT-00008", "MAG-SFX", ("MT15-26-0101", "MT15-26-0102")),
    ("ELN-VAR-00006", "MAG-SOU", ("VF22-26-0201",)),
)
D = Decimal


def _components(item):
    return (
        Asset.objects.filter(spare_item=item, node_type=NodeType.COMPONENT, deleted_at__isnull=True)
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .order_by("code")
    )


def _declare(item, prefix: str, user, rng: random.Random) -> int:
    declared = 0
    for rank, component in enumerate(_components(item), start=1):
        if serial_mounting.mounted_unit(component) is not None:
            continue
        since = D(component.usage_since_install or 0)
        previous = D(rng.choice((0, 0, 4000, 8000, 12000)))
        serial_mounting.declare(
            component,
            user=user,
            serial_number=f"{prefix}-{20 + rank % 5:02d}-{rank:04d}",
            condition="USED" if previous else "NEW",
            cumulative_usage=since + previous,
            usage_since_repair=since,
        )
        declared += 1
    return declared


def _receive_new(org, user, moment) -> int:
    received = 0
    for code, warehouse_code, numbers in NEW_UNITS:
        item = Item.objects.filter(organisation=org, code=code).first()
        warehouse = Warehouse.objects.filter(site__organisation=org, code=warehouse_code).first()
        if item is None or warehouse is None:
            continue
        if SerialUnit.objects.filter(item=item, serial_number__in=numbers).exists():
            continue
        cost = item.reference_cost or D(0)
        stock.receive(
            item,
            warehouse,
            len(numbers),
            cost,
            user=user,
            performed_at=moment,
            serial_numbers=list(numbers),
            comment="Entrée de pièces neuves (jeu de démonstration)",
        )
        received += len(numbers)
    return received


def _replacement(org, user, items) -> str | None:
    """Sur un OT en cours : pose d'une unité neuve, unité déposée « à réparer »."""
    from apps.work.models import BaseState, WorkOrder
    from apps.work.services import components

    if MountingHistory.objects.filter(
        machine__site__organisation=org,
        serial_unit__isnull=False,
        mount_work_order__isnull=False,
    ).exists():
        return None
    reason = LookupValue.objects.filter(
        organisation=org, domain="removal_reason", code="USURE"
    ).first()
    orders = WorkOrder.objects.filter(
        organisation=org, base_state=BaseState.IN_PROGRESS, asset__isnull=False
    ).select_related("asset", "site")
    for work_order in orders.order_by("code"):
        candidates = Asset.objects.filter(
            path__startswith=work_order.asset.path,
            node_type=NodeType.COMPONENT,
            spare_item__in=items,
            deleted_at__isnull=True,
        ).select_related("spare_item")
        for component in candidates.order_by("code"):
            if serial_mounting.mounted_unit(component) is None:
                continue
            warehouse = Warehouse.objects.filter(site=work_order.site, is_default=True).first()
            unit = SerialUnit.objects.filter(
                item=component.spare_item, warehouse=warehouse, state=SerialState.IN_STOCK
            ).first()
            if unit is None or reason is None:
                continue
            components.replace_component(
                work_order,
                user=user,
                component=component,
                removal_reason=reason,
                warehouse=warehouse,
                serial_unit=unit,
                removed_unit_destination="REPAIR",
                removal_comment="Roulements bruyants, échauffement",
            )
            return f"{component.code} ({work_order.code})"
    return None


def seed_serials(org: Organisation) -> str:
    with transaction.atomic():
        return _seed(org)


def _seed(org: Organisation) -> str:
    rng = random.Random(20)  # noqa: S311 (jeu de démonstration reproductible)
    user = User.objects.filter(organisation=org, email="magasinier@demo.gmao").first()
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    items = []
    converted = declared = 0
    for code, prefix in SERIAL_ITEMS:
        item = Item.objects.filter(organisation=org, code=code).first()
        if item is None:
            continue
        if item.tracking != Tracking.SERIAL:
            serials.convert_to_serial(item, user=user)
            item.refresh_from_db()
            converted += 1
        items.append(item)
        declared += _declare(item, prefix, manager, rng)
    received = _receive_new(org, user, timezone.now() - timedelta(days=20))
    replaced = _replacement(org, manager, items)
    summary = (
        f"rotables : {converted} articles suivis par n° de série, {declared} unités montées "
        f"déclarées, {received} unités neuves reçues"
    )
    return summary + (f", remplacement sur {replaced}" if replaced else "")
