"""Jeu de démonstration du réapprovisionnement (lot 11.3, tâche 7)."""

import pytest
from django.core import mail

from apps.assets.seed import seed_assets, seed_bom
from apps.core.models import Notification
from apps.core.seed import seed_core
from apps.inventory.models import ReplenishmentPolicy
from apps.inventory.seed import seed_items
from apps.inventory.seed_classification import seed_classification
from apps.inventory.seed_counts import seed_counts
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing import selectors
from apps.purchasing.models import PurchaseRequest
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.seed_replenishment import AUTO_ORIGINS, seed_replenishment
from apps.purchasing.seed_scoring import seed_scoring
from apps.purchasing.seed_tracking import seed_tracking
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_the_replenishment_seed(django_capture_on_commit_callbacks):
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
        seed_counts(org)
        mail.outbox.clear()
        summary = seed_replenishment(org)
    with django_capture_on_commit_callbacks(execute=True):
        assert seed_replenishment(org) == summary

    policies = ReplenishmentPolicy.objects.filter(item_stock__warehouse__site__organisation=org)
    assert policies.filter(computed_at__isnull=False).count() == policies.count() > 0
    # Deux lignes forcées ; une troisième si aucune ligne calendaire n'est sous son niveau.
    assert 2 <= policies.filter(is_manual=True).count() <= 3
    assert policies.filter(applied_at__isnull=False).count() > 2
    automatic = PurchaseRequest.objects.filter(organisation=org, origin__in=AUTO_ORIGINS)
    origins = set(automatic.values_list("origin", flat=True))
    assert {"REORDER", "CALENDAR", "JUST_IN_TIME", "ON_DEMAND", "SAFETY_STOCK"} <= origins
    assert set(automatic.values_list("status", flat=True)) == {"DRAFT"}
    assert automatic.filter(origin="SAFETY_STOCK", priority="URGENT").exists()
    assert 5 <= automatic.count() <= 15
    alerts = Notification.objects.filter(event_type="SAFETY_STOCK")
    assert alerts.exists() and not alerts.filter(email=True).exists()
    assert automatic.get(origin="JUST_IN_TIME").work_order.base_state == "PLANNED"
    assert selectors.supply_risks(org)["single_source"]
    assert mail.outbox == []
    assert summary.startswith("réapprovisionnement :")
