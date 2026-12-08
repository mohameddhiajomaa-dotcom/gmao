"""Jeu de démonstration des inventaires (lot 11.2)."""

import pytest

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import StockCount, StockCountLine, Warehouse
from apps.inventory.seed import seed_items
from apps.inventory.seed_classification import seed_classification
from apps.inventory.seed_counts import seed_counts
from apps.inventory.seed_stock import seed_stock
from apps.inventory.services import counts
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.seed_scoring import seed_scoring
from apps.purchasing.seed_tracking import seed_tracking
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_the_counts_seed(django_capture_on_commit_callbacks):
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_work_history(org)
    seed_stock(org)
    with django_capture_on_commit_callbacks(execute=True):
        seed_purchasing(org)
        seed_tracking(org)
        seed_scoring(org)
        seed_classification(org)
        summary = seed_counts(org)
        assert seed_counts(org) == summary

    rows = StockCount.objects.filter(warehouse__site__organisation=org)
    validated = rows.get(status="VALIDATED")
    adjusted = validated.lines.filter(adjustment__isnull=False)
    assert adjusted.count() == 2
    assert adjusted.filter(variance__lt=0).count() == 1
    in_progress = rows.get(status="IN_PROGRESS", mode="CYCLE")
    assert in_progress.lines.filter(counted_qty__isnull=False).exists()
    assert in_progress.lines.filter(counted_qty__isnull=True).exists()
    on_demand = rows.get(mode="ON_DEMAND")
    assert on_demand.status == "DRAFT" and on_demand.selection.get("categories")
    annual = rows.get(mode="ANNUAL")
    assert (annual.status, annual.warehouse.site.code) == ("DRAFT", "SOU")
    assert annual.planned_on is not None
    sfax = Warehouse.objects.get(site__organisation=org, site__code="SFX", is_default=True)
    assert counts.due_lines(sfax)
    # Toutes les lignes d'un inventaire ouvert sont dans un seul inventaire ouvert.
    open_lines = StockCountLine.objects.filter(
        stock_count__warehouse__site__organisation=org,
        stock_count__status__in=["DRAFT", "IN_PROGRESS", "COUNTED"],
    )
    pairs = list(open_lines.values_list("item_stock_id", "lot_id"))
    assert len(pairs) == len(set(pairs))
