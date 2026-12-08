"""Jeu de démonstration du suivi des commandes et des réceptions (lot 10.1)."""

from decimal import Decimal

import pytest
from django.core import mail
from django.db.models import Sum

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import ItemStock, StockMovement
from apps.inventory.seed import seed_items
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing import selectors
from apps.purchasing.models import (
    NonConformity,
    PurchaseOrder,
    PurchaseOrderLine,
    Receipt,
    Shipment,
)
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.seed_tracking import seed_tracking
from apps.purchasing.services.tracking import work_orders_of
from apps.work.models import WorkOrder
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def stock_total(org) -> Decimal:
    return ItemStock.objects.filter(warehouse__site__organisation=org).aggregate(
        total=Sum("qty_on_hand")
    )["total"]


def test_the_tracking_seed(django_capture_on_commit_callbacks):
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_items(org)
    seed_assets(org)
    seed_bom(org)
    seed_people(org)
    seed_rates(org)
    seed_work(org)
    seed_work_history(org)
    seed_stock(org)
    with django_capture_on_commit_callbacks(execute=True):
        seed_purchasing(org)
    replenishments = StockMovement.objects.filter(
        item_stock__warehouse__site__organisation=org, comment="Réapprovisionnement"
    ).count()
    historic_stock = stock_total(org)

    with django_capture_on_commit_callbacks(execute=True):
        summary = seed_tracking(org)
        assert seed_tracking(org) == summary
    assert mail.outbox == []

    # Historique : chaque recomplètement trimestriel a son BC reçu, lié au mouvement existant ;
    # chaque OT clôturé a un achat direct de pièce hors catalogue (sans entrée en stock).
    linked = StockMovement.objects.filter(
        comment="Réapprovisionnement", receipt_line__isnull=False
    ).count()
    assert linked == replenishments
    orders = PurchaseOrder.objects.filter(organisation=org, status__in=["RECEIVED", "CLOSED"])
    assert orders.count() >= 40
    assert Receipt.objects.filter(purchase_order__in=orders).count() == orders.count()
    direct = PurchaseOrderLine.objects.filter(purchase_order__in=orders, work_order__isnull=False)
    assert direct.exists() and not direct.filter(receipt_lines__stock_movement__isnull=False)
    assert orders.exclude(code__startswith="BC-2026").exists()  # années passées
    lines = PurchaseOrderLine.objects.filter(purchase_order__in=orders)
    assert lines.filter(initial_promised_on__isnull=False).count() == lines.count()
    assert lines.filter(reschedule_count__gt=0).exists()
    assert NonConformity.objects.filter(organisation=org, status="CLOSED").exists()

    # En cours : une ligne en retard sur un OT en attente de pièces, une expédition en douane,
    # une non-conformité ouverte et une réclamée.
    waiting = WorkOrder.objects.filter(organisation=org, base_state="WAITING_PARTS")
    late = [
        line
        for line in selectors.tracked_lines(
            PurchaseOrderLine.objects.filter(purchase_order__organisation=org)
        )
        if line.late_days > 0
    ]
    waiting_ids = set(waiting.values_list("pk", flat=True))
    assert any({row.pk for row in work_orders_of(line)} & waiting_ids for line in late)
    assert Shipment.objects.filter(purchase_order__organisation=org, status="AT_CUSTOMS").exists()
    assert NonConformity.objects.filter(organisation=org, status="OPEN").exists()
    assert NonConformity.objects.filter(organisation=org, status="CLAIMED").exists()
    assert PurchaseOrder.objects.filter(
        organisation=org, status="SENT", supplier_order_ref=""
    ).exists()

    # Le stock reconstitué du lot 8 n'a pas bougé (hors réceptions en cours du jeu).
    current = StockMovement.objects.filter(
        item_stock__warehouse__site__organisation=org, receipt_line__isnull=False
    ).exclude(comment="Réapprovisionnement")
    added = current.aggregate(total=Sum("quantity"))["total"] or Decimal(0)
    assert stock_total(org) == historic_stock + added
