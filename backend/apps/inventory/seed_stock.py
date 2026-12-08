"""Stock de démonstration reconstitué sur 18 mois (lot 8, choix de l'utilisateur du 2026-11-10).

Magasins et emplacements ; pour chaque article stocké utilisé sur un site (nomenclatures et pièces
des OT) : stock initial il y a 18 mois, entrées trimestrielles à prix en légère hausse, sorties
datées des OT de l'historique (au CUMP du moment, chronologiquement), quelques lots qui périment
bientôt, ajustements et un rebut ; les OT approuvés ou planifiés réservent leurs pièces."""

import random
from collections import defaultdict
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.models import LookupValue, Organisation, Site, User
from apps.inventory.models import (
    Item,
    ItemStock,
    StockMovement,
    StockPolicy,
    Tracking,
    Warehouse,
)
from apps.inventory.services import stock, warehouses

HISTORY_DAYS = 548
QUARTER = 91
WAREHOUSES = (
    # site, code, nom, principal, grille (allées, étagères, niveaux)
    ("SFX", "MAG-SFX", "Magasin central de Sfax", True, ("A-C", 4, 3)),
    ("SFX", "MAG-SFX-ELE", "Atelier électrique", False, ("A", 4, 3)),
    ("SOU", "MAG-SOU", "Magasin de Sousse", True, ("A-C", 4, 3)),
)
ELECTRIC_PREFIXES = ("ELE-", "AUT-")
D = Decimal


def _qty(value) -> Decimal:
    return D(value).quantize(D("1"), rounding=ROUND_HALF_UP)


def _summary(org) -> str:
    lines = ItemStock.objects.filter(warehouse__site__organisation=org)
    value = sum((line.value for line in lines), D(0))
    movements = StockMovement.objects.filter(item_stock__warehouse__site__organisation=org).count()
    bins = sum(
        warehouse.bins.count() for warehouse in Warehouse.objects.filter(site__organisation=org)
    )
    count = Warehouse.objects.filter(site__organisation=org).count()
    return (
        f"{count} magasins, {bins} emplacements, "
        f"{lines.filter(qty_on_hand__gt=0).count()} lignes de stock, valeur {value:.3f} TND, "
        f"{movements} mouvements sur 18 mois"
    )


def _warehouses(org, storekeeper) -> dict[str, Warehouse]:
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    manager = getattr(storekeeper, "employee", None) if storekeeper else None
    result = {}
    for site_code, code, name, default, grid in WAREHOUSES:
        site = sites.get(site_code)
        if site is None:
            continue
        warehouse = Warehouse.objects.filter(site=site, code=code).first()
        if warehouse is None:
            warehouse = warehouses.save_warehouse(
                Warehouse(site=site, code=code, name=name, is_default=default, manager=manager),
                user=storekeeper,
            )
        aisles, racks, levels = grid
        warehouses.generate_bins(
            warehouse, aisles=aisles, racks=racks, levels=levels, slots=0, user=storekeeper
        )
        result[code] = warehouse
    return result


def _usage(org) -> dict:
    """Articles stockés utilisés par site : quantité installée (nomenclatures) et pièces des OT."""
    from apps.assets.models import BomLine
    from apps.work.models import WorkOrderPart

    installed: dict = defaultdict(D)
    for site_id, item_id, quantity in BomLine.objects.filter(
        asset__site__organisation=org, item__stock_policy=StockPolicy.STOCKED
    ).values_list("asset__site_id", "item_id", "installed_quantity"):
        installed[(site_id, item_id)] += quantity
    for site_id, item_id in WorkOrderPart.objects.filter(
        work_order__organisation=org, item__stock_policy=StockPolicy.STOCKED
    ).values_list("work_order__site_id", "item_id"):
        installed.setdefault((site_id, item_id), D(1))
    return installed


def _lot_fields(item, moment, rng, serial: int) -> dict:
    if item.tracking != Tracking.LOT:
        return {}
    life = max(item.shelf_life_days or 0, 730)
    return {
        "lot_number": f"L{moment:%y%m}-{serial:03d}",
        "expires_on": (moment + timedelta(days=life + rng.randint(0, 60))).date(),
    }


def _after(moment, *lines):
    """Date d'un mouvement ajouté après coup : jamais avant le dernier mouvement de ses lignes
    (le CUMP suit l'ordre chronologique)."""
    latest = [line.last_movement_at for line in lines if line.last_movement_at is not None]
    return max([moment, *(value + timedelta(minutes=1) for value in latest)])


def assign_bins(org: Organisation) -> int:
    """Emplacement par défaut des lignes qui n'en ont pas (bloc 5.2, E65) : les emplacements
    actifs du magasin dans l'ordre de leur code, les lignes dans l'ordre des articles, en
    boucle. Idempotent : une ligne déjà placée n'est pas déplacée."""
    from apps.inventory.models import Bin

    placed = 0
    for warehouse in Warehouse.objects.filter(site__organisation=org).order_by("code"):
        bins = list(Bin.objects.filter(warehouse=warehouse, is_active=True).order_by("code"))
        if not bins:
            continue
        lines = ItemStock.objects.filter(warehouse=warehouse, default_bin__isnull=True).order_by(
            "item__code"
        )
        taken = ItemStock.objects.filter(warehouse=warehouse, default_bin__isnull=False).count()
        for index, line in enumerate(lines, start=taken):
            ItemStock.objects.filter(pk=line.pk).update(default_bin=bins[index % len(bins)])
            placed += 1
    return placed


@transaction.atomic
def seed_stock(org: Organisation) -> str:
    """Idempotent : ne fait rien si l'organisation a déjà des mouvements de stock (sauf placer
    les lignes sans emplacement)."""
    summary = _seed_stock(org)
    assign_bins(org)
    return summary


def _seed_stock(org: Organisation) -> str:
    from apps.work.models import BaseState, WorkOrder, WorkOrderPart
    from apps.work.services import parts_stock

    if StockMovement.objects.filter(item_stock__warehouse__site__organisation=org).exists():
        return _summary(org)
    rng = random.Random(2034)  # noqa: S311 (jeu de démonstration)
    storekeeper = User.objects.filter(organisation=org, email="magasinier@demo.gmao").first()
    admin = User.objects.filter(organisation=org, email="admin@demo.gmao").first()
    # Les articles périssables se suivent par lot (graisses, colles, joints : SPEC 10.1).
    Item.objects.filter(organisation=org, has_expiry=True, tracking=Tracking.NONE).update(
        tracking=Tracking.LOT
    )
    stores = _warehouses(org, storekeeper)
    by_site = {
        warehouse.site_id: warehouse for warehouse in stores.values() if warehouse.is_default
    }
    now = timezone.now()
    start = now - timedelta(days=HISTORY_DAYS)

    # Pièces des OT à sortir (déclarées avant le lot 8), par site et article, dans l'ordre.
    parts = (
        WorkOrderPart.objects.filter(
            work_order__organisation=org,
            item__stock_policy=StockPolicy.STOCKED,
            quantity_used__gt=0,
        )
        .exclude(stock_movements__isnull=False)
        .select_related("work_order", "item")
    )
    issues: dict = defaultdict(list)
    for part in parts:
        moment = part.work_order.actual_start or part.work_order.created_at
        issues[(part.work_order.site_id, part.item_id)].append((moment, part))

    items = Item.objects.in_bulk({item_id for _site, item_id in _usage(org)})
    serial = 0
    for (site_id, item_id), installed in sorted(_usage(org).items(), key=lambda row: str(row[0])):
        warehouse = by_site.get(site_id)
        item = items.get(item_id)
        if warehouse is None or item is None:
            continue
        price = (item.reference_cost or D("10")) * D(str(rng.uniform(0.95, 1.05)))
        level = max(_qty(installed * 2), D(2))
        serial += 1
        stock.receive(
            item,
            warehouse,
            level,
            price,
            user=storekeeper,
            performed_at=start,
            comment="Stock initial",
            **_lot_fields(item, start, rng, serial),
        )
        events = sorted(issues.get((site_id, item_id), []), key=lambda row: row[0])
        quarter = start + timedelta(days=QUARTER)
        consumed = D(0)
        for moment, part in events:
            while quarter < moment:
                if consumed > 0:  # recomplètement trimestriel, prix en hausse de 1 à 4 %
                    price *= D(str(rng.uniform(1.01, 1.04)))
                    serial += 1
                    stock.receive(
                        item,
                        warehouse,
                        consumed,
                        price,
                        user=storekeeper,
                        performed_at=quarter,
                        comment="Réapprovisionnement",
                        **_lot_fields(item, quarter, rng, serial),
                    )
                    consumed = D(0)
                quarter += timedelta(days=QUARTER)
            line = stock.line_for(item, warehouse)
            if line.qty_available < part.quantity_used:  # dépannage avant l'intervention
                serial += 1
                missing = part.quantity_used - line.qty_available
                stock.receive(
                    item,
                    warehouse,
                    missing,
                    price,
                    user=storekeeper,
                    performed_at=moment - timedelta(days=1),
                    comment="Achat de dépannage",
                    **_lot_fields(item, moment - timedelta(days=1), rng, serial),
                )
            work_order = part.work_order
            stock.issue(
                item,
                warehouse,
                part.quantity_used,
                user=storekeeper,
                work_order=work_order,
                work_order_part=part,
                asset=work_order.asset,
                performed_at=moment,
            )
            consumed += part.quantity_used
            part.warehouse = warehouse
            parts_stock._sync(part, user=storekeeper)

    # Deux lots qui périment sous 30 jours.
    perishable = list(
        Item.objects.filter(
            organisation=org, tracking=Tracking.LOT, stock_lines__warehouse__in=stores.values()
        ).distinct()[:2]
    )
    sfx = stores.get("MAG-SFX")
    for index, item in enumerate(perishable):
        if sfx is None:
            break
        moment = _after(now - timedelta(days=200 + index * 20), stock.line_for(item, sfx))
        stock.receive(
            item,
            sfx,
            D(2),
            (item.reference_cost or D("10")),
            user=storekeeper,
            performed_at=moment,
            lot_number=f"LOT-COURT-{index + 1}",
            expires_on=(now + timedelta(days=12 + index * 10)).date(),
            comment="Lot à date courte",
        )

    # Transfert vers l'atelier électrique, ajustements d'inventaire et un rebut.
    atelier = stores.get("MAG-SFX-ELE")
    lines = list(
        ItemStock.objects.filter(warehouse=sfx, qty_on_hand__gte=4).select_related("item")
        if sfx is not None
        else []
    )
    electric = [line for line in lines if line.item.code.startswith(ELECTRIC_PREFIXES)]
    for line in electric[:6]:
        if atelier is not None and line.item.tracking != Tracking.LOT:
            moment = _after(
                now - timedelta(days=60),
                stock.line_for(line.item, sfx),
                stock.line_for(line.item, atelier),
            )
            stock.transfer(line.item, sfx, atelier, D(2), user=storekeeper, performed_at=moment)
    plain = [line for line in lines if line.item.tracking != Tracking.LOT]
    for index, line in enumerate(plain[:3]):
        stock.adjust(
            line.item,
            sfx,
            D(1) if index % 2 == 0 else D(-1),
            user=storekeeper,
            comment="Écart constaté au comptage",
            performed_at=_after(now - timedelta(days=20 + index), stock.line_for(line.item, sfx)),
        )
    reason = LookupValue.objects.filter(organisation=org, domain="scrap_reason").first()
    if plain[3:4] and reason is not None:
        stock.scrap(
            plain[3].item,
            sfx,
            D(1),
            user=storekeeper,
            reason=reason,
            comment="Pièce abîmée au déballage",
            performed_at=_after(now - timedelta(days=10), stock.line_for(plain[3].item, sfx)),
        )

    # Pièces des OT ouverts : sortie de ce qui a été déclaré, réservation du reste.
    for work_order in WorkOrder.objects.filter(
        organisation=org,
        base_state__in=[
            BaseState.APPROVED,
            BaseState.PLANNED,
            BaseState.WAITING_PARTS,
            BaseState.IN_PROGRESS,
        ],
    ):
        parts_stock.reserve(work_order, user=admin)
    return _summary(org)
