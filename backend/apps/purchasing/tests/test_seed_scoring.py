"""Jeu de démonstration de la pondération et des classements (lot 10.2)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import Item
from apps.inventory.seed import seed_items
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing.models import SupplierScoring
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.seed_scoring import seed_scoring
from apps.purchasing.seed_tracking import seed_tracking
from apps.purchasing.services import ranking
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_the_scoring_seed(django_capture_on_commit_callbacks):
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_work_history(org)
    seed_stock(org)
    with django_capture_on_commit_callbacks(execute=True):
        seed_purchasing(org)
        seed_tracking(org)
        summary = seed_scoring(org)
        assert seed_scoring(org) == summary

    scoring = SupplierScoring.objects.get(organisation=org)
    assert float(scoring.consistency_ratio) <= 0.10
    assert max(scoring.weights, key=scoring.weights.get) == "CONFORMITY"
    assert min(scoring.weights, key=scoring.weights.get) == "LEAD_TIME"

    items = Item.objects.filter(organisation=org, supplier_items__is_active=True).distinct()
    rows = ranking.rank_items(org, items)
    assert any(not row["main_is_best"] for row in rows)
    assert any(
        candidate["no_history"] for item in items for candidate in ranking.rank_item(item)["rows"]
    )
    today = timezone.localdate()
    assert ranking.rank_suppliers(org, start=today - timedelta(days=365), end=today)
