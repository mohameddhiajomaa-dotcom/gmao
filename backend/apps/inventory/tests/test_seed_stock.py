"""Stock de démonstration sur 18 mois (lot 8)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.db.models import F, Sum
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import ItemStock, Lot, Reservation, StockMovement, Warehouse
from apps.inventory.seed import seed_items
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.work.models import WorkOrderPart
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_the_stock_seed():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_items(org)
    seed_assets(org)
    seed_bom(org)
    seed_people(org)
    seed_rates(org)
    seed_work(org)
    seed_work_history(org)

    summary = seed_stock(org)
    movements = StockMovement.objects.filter(item_stock__warehouse__site__organisation=org)
    count = movements.count()
    # Bloc 5.2 : chaque ligne de stock a un emplacement de son magasin, attribué une fois.
    lines = ItemStock.objects.filter(warehouse__site__organisation=org)
    assert not lines.filter(default_bin__isnull=True).exists()
    assert not lines.exclude(default_bin__warehouse=F("warehouse")).exists()
    placed = dict(lines.values_list("pk", "default_bin_id"))
    assert seed_stock(org) == summary
    assert dict(lines.values_list("pk", "default_bin_id")) == placed
    assert movements.count() == count
    assert summary.startswith("3 magasins")

    warehouses = Warehouse.objects.filter(site__organisation=org)
    assert warehouses.count() == 3
    assert warehouses.filter(is_default=True).values("site").distinct().count() == 2
    assert movements.filter(performed_at__lte=timezone.now() - timedelta(days=500)).exists()

    for line in ItemStock.objects.filter(warehouse__site__organisation=org):
        total = line.movements.aggregate(total=Sum("quantity"))["total"] or Decimal(0)
        assert line.qty_on_hand == total, line
        last = line.movements.order_by("performed_at", "created_at").last()
        if last is not None:
            assert line.average_cost == last.average_cost_after, line

    stocked_parts = WorkOrderPart.objects.filter(
        work_order__organisation=org,
        work_order__base_state="CLOSED",
        item__stock_policy="STOCKED",
        quantity_used__gt=0,
    )
    assert stocked_parts.exists()
    for part in stocked_parts:
        issued = part.stock_movements.aggregate(qty=Sum("quantity"), cost=Sum("total_cost"))
        assert -issued["qty"] == part.quantity_used, part
        assert -issued["cost"] == part.cost, part

    today = timezone.localdate()
    soon = Lot.objects.filter(
        item__organisation=org,
        expires_on__gte=today,
        expires_on__lte=today + timedelta(days=30),
        stock_lines__quantity__gt=0,
    ).distinct()
    assert soon.count() >= 2
    assert Reservation.objects.filter(
        work_order__organisation=org,
        work_order__base_state__in=["APPROVED", "PLANNED"],
        status="ACTIVE",
    ).exists()
    assert movements.filter(movement_type="SCRAP", reason__isnull=False).exists()
