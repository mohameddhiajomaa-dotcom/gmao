"""Jeu de démonstration des achats (lot 9)."""

from collections import Counter
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core import mail
from django.db.models import Count, Q
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import ItemStock
from apps.inventory.seed import seed_items
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing.models import (
    Contract,
    PriceHistory,
    PurchaseOrder,
    PurchaseRequest,
    SupplierItem,
)
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.services import on_order
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_the_purchasing_seed(django_capture_on_commit_callbacks):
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
        summary = seed_purchasing(org)
        assert seed_purchasing(org) == summary
    assert mail.outbox == []

    # Conditions d'achat : 1 à 3 fournisseurs par article stocké, un seul principal.
    per_item = (
        SupplierItem.objects.filter(item__organisation=org)
        .values("item")
        .annotate(total=Count("id"), main=Count("id", filter=Q(preference_rank=1, is_active=True)))
    )
    assert per_item and all(1 <= row["total"] <= 3 and row["main"] == 1 for row in per_item)
    assert SupplierItem.objects.filter(item__organisation=org, currency="EUR").exists()
    oldest = timezone.localdate() - timedelta(days=450)
    for row in SupplierItem.objects.filter(item__organisation=org)[:20]:
        points = PriceHistory.objects.filter(supplier_item=row)
        assert 3 <= points.count() <= 6
        assert points.order_by("effective_on").first().effective_on <= oldest

    # Contrats : 2 de maintenance (dont un sous 30 jours), 1 de sous-traitance, 3 garanties.
    contracts = Contract.objects.filter(site__organisation=org)
    types = Counter(contracts.values_list("contract_type", flat=True))
    assert types == {"MAINTENANCE": 2, "SUBCONTRACTING": 1, "WARRANTY": 3}
    soon = timezone.localdate() + timedelta(days=30)
    assert contracts.filter(contract_type="MAINTENANCE", ends_on__lte=soon).count() == 1
    assert all(row.assets.exists() for row in contracts.filter(contract_type="WARRANTY"))

    # DA et BC.
    requests = PurchaseRequest.objects.filter(organisation=org)
    assert Counter(requests.values_list("status", flat=True)) == {
        "DRAFT": 2,
        "SUBMITTED": 2,
        "APPROVED": 3,
        "REJECTED": 1,
        "ORDERED": 2,
    }
    assert requests.filter(origin="WORK_ORDER", status="APPROVED").count() == 1
    big = requests.get(estimated_total=Decimal("8200.000"))
    assert (big.status, big.current_level) == ("SUBMITTED", 2)
    assert list(big.approvals.values_list("level", "decision")) == [(1, "APPROVED")]
    orders = PurchaseOrder.objects.filter(organisation=org)
    assert Counter(orders.values_list("status", flat=True)) == {
        "DRAFT": 1,
        "SENT": 2,
        "CANCELLED": 1,
    }
    foreign = orders.get(status="SENT", currency="EUR")
    assert foreign.exchange_rate and foreign.exchange_rate > 1

    # Quantités en commande cohérentes avec les DA approuvées et les BC envoyés.
    lines = ItemStock.objects.filter(warehouse__site__organisation=org, qty_on_order__gt=0)
    assert lines.exists()
    for line in lines:
        assert line.qty_on_order == on_order.quantity_on_order(line.item, line.warehouse), line
