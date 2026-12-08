"""Jeu de démonstration de la classification et des politiques (lot 11.1)."""

import pytest

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import Item, ItemClassification, ItemScoring, SupplyPolicy
from apps.inventory.seed import seed_items
from apps.inventory.seed_classification import seed_classification
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.seed_scoring import seed_scoring
from apps.purchasing.seed_tracking import seed_tracking
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_the_classification_seed(django_capture_on_commit_callbacks):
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
        summary = seed_classification(org)
        assert seed_classification(org) == summary

    scoring = ItemScoring.objects.get(organisation=org)
    assert float(scoring.consistency_ratio) <= 0.10
    top = sorted(scoring.weights, key=scoring.weights.get, reverse=True)[:2]
    assert set(top) == {"CRITICALITY", "ASSET_CRITICALITY"}

    stocked = Item.objects.filter(organisation=org, stock_policy="STOCKED")
    assert stocked.exists()
    assert not stocked.filter(classification__isnull=True).exists()
    rows = ItemClassification.objects.filter(item__organisation=org)
    assert set(rows.values_list("importance", flat=True)) == {"A", "B", "C"}
    # Consommation régulière des consommables : demandes régulières et variables, fréquentes.
    assert {"X", "Y"} <= set(rows.values_list("xyz", flat=True))
    assert rows.filter(fsn="F").count() >= 10
    proposed = set(rows.values_list("proposed_policy", flat=True))
    assert {"CALENDAR", "REORDER_POINT", "ON_DEMAND"} <= proposed

    chosen = set(Item.objects.filter(organisation=org).values_list("supply_policy", flat=True))
    assert set(SupplyPolicy.values) <= chosen
    to_confirm = Item.objects.filter(organisation=org, supply_policy="").count()
    assert 1 <= to_confirm <= 15
    assert Item.objects.filter(organisation=org, count_frequency_days__isnull=False).exists()
