"""Inventaires de démonstration (lot 11.2, E41).

Les dates de dernier comptage sont réparties selon la fréquence de chaque article, de sorte
qu'une partie des lignes soit due. Puis, sur le magasin principal de Sfax : un inventaire
tournant compté et validé par le responsable (un manque et un surplus ajustés au CUMP), un
inventaire tournant en cours (la moitié des lignes comptées par la magasinière) et un inventaire
à la demande en brouillon sur une famille ; sur Sousse, l'inventaire annuel prévu fin décembre.

Les ajustements sont des mouvements réels, datés du moment du jeu (le grand livre reste
cohérent) : l'inventaire validé l'est donc « aujourd'hui »."""

import zlib
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.models import Organisation, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import (
    CountMode,
    ItemCategory,
    ItemStock,
    LotStock,
    StockCount,
    StockPolicy,
    Tracking,
    Warehouse,
)
from apps.inventory.services import counts
from apps.inventory.services.classification import effective_count_days

VALIDATED_LINES = 8
IN_PROGRESS_LINES = 10
# Part des lignes en retard : le décalage tiré va jusqu'à 4/3 de la fréquence (≈ 25 % dues).
SPREAD = Decimal("1.33")


def _summary(org) -> str:
    rows = StockCount.objects.filter(warehouse__site__organisation=org)
    if not rows.exists():
        return "inventaires : aucun"
    by_status = {
        status: rows.filter(status=status).count()
        for status in ("DRAFT", "IN_PROGRESS", "COUNTED", "VALIDATED")
    }
    return (
        f"inventaires : {rows.count()} ({by_status['VALIDATED']} validé, "
        f"{by_status['IN_PROGRESS']} en cours, {by_status['DRAFT']} en brouillon)"
    )


def _spread_last_counts(org, today: date) -> None:
    """Dernier comptage de chaque ligne : un âge stable (tiré du code) entre 0 et 4/3 de la
    fréquence de l'article ; au-delà de la fréquence, la ligne est due."""
    lines = ItemStock.objects.filter(
        warehouse__site__organisation=org,
        item__deleted_at__isnull=True,
        item__stock_policy=StockPolicy.STOCKED,
    ).select_related("item__classification", "warehouse")
    for line in lines:
        days = effective_count_days(line.item)
        seed = zlib.crc32(f"{line.item.code}/{line.warehouse.code}".encode())
        age = seed % int(days * SPREAD + 1)
        ItemStock.objects.filter(pk=line.pk).update(last_counted_on=today - timedelta(days=age))


def _expected(line) -> Decimal:
    if line.lot_id is not None:
        row = LotStock.objects.filter(lot_id=line.lot_id, item_stock_id=line.item_stock_id).first()
        return row.quantity if row is not None else Decimal(0)
    return line.item_stock.qty_on_hand


def _ordered(count):
    return list(
        count.lines.select_related("item_stock__item").order_by(
            "item_stock__item__code", "lot__number"
        )
    )


def _record_all(count, user, *, variances=None) -> None:
    """Compte chaque ligne à sa quantité attendue ; `variances` = {index de ligne: écart}."""
    variances = variances or {}
    for index, line in enumerate(_ordered(count)):
        counted = max(_expected(line) + variances.get(index, Decimal(0)), Decimal(0))
        counts.record(line, counted_qty=counted, user=user)


def _variance_slots(count) -> dict:
    """Un manque d'une unité sur une ligne d'un article non suivi par lot qui a du stock, un
    surplus d'une unité sur une autre."""
    slots: dict = {}
    for index, line in enumerate(_ordered(count)):
        if line.item_stock.item.tracking == Tracking.LOT:
            continue
        if Decimal(-1) not in slots.values() and line.item_stock.qty_on_hand >= 1:
            slots[index] = Decimal(-1)
        elif Decimal(1) not in slots.values():
            slots[index] = Decimal(1)
        if len(slots) == 2:
            break
    return slots


def _family_with_lines(org, warehouse):
    for family in ItemCategory.objects.filter(organisation=org, parent__isnull=True).order_by(
        "code"
    ):
        if counts.select_lines(warehouse, categories=[family.pk]):
            return family
    return None


@transaction.atomic
def seed_counts(org: Organisation) -> str:
    if StockCount.objects.filter(warehouse__site__organisation=org).exists():
        return _summary(org)
    storekeeper = User.objects.filter(organisation=org, email="magasinier@demo.gmao").first()
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    sfax = Warehouse.objects.filter(
        site__organisation=org, site__code="SFX", is_default=True
    ).first()
    sousse = Warehouse.objects.filter(
        site__organisation=org, site__code="SOU", is_default=True
    ).first()
    if sfax is None or storekeeper is None or manager is None:
        return _summary(org)
    today = timezone.localdate()
    with suppressed():
        _spread_last_counts(org, today)

        validated = counts.create_count(
            sfax, user=storekeeper, mode=CountMode.CYCLE, limit=VALIDATED_LINES
        )
        _record_all(validated, storekeeper, variances=_variance_slots(validated))
        counts.finish(validated, user=storekeeper)
        counts.validate(validated, user=manager, comment="Écarts vérifiés avec la magasinière.")

        in_progress = counts.create_count(
            sfax, user=storekeeper, mode=CountMode.CYCLE, limit=IN_PROGRESS_LINES
        )
        lines = _ordered(in_progress)
        for line in lines[: len(lines) // 2]:
            counts.record(line, counted_qty=_expected(line), user=storekeeper)

        family = _family_with_lines(org, sfax)
        if family is not None:
            counts.create_count(
                sfax,
                user=storekeeper,
                mode=CountMode.ON_DEMAND,
                planned_on=today + timedelta(days=7),
                selection={"categories": [str(family.pk)]},
            )

        if sousse is not None and ItemStock.objects.filter(warehouse=sousse).exists():
            counts.create_count(
                sousse,
                user=manager,
                mode=CountMode.ANNUAL,
                planned_on=date(today.year, 12, 28),
            )
    return _summary(org)
