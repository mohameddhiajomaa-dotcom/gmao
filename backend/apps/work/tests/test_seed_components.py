"""Jeu de démonstration du remplacement de composant (lot 12.1, tâche 4)."""

import pytest
from django.core import mail

from apps.assets.models import MountingHistory
from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.models import MovementType
from apps.inventory.seed import seed_items
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing.seed import seed_purchasing
from apps.work.seed import seed_work, seed_work_history
from apps.work.seed_components import seed_components

pytestmark = pytest.mark.django_db


def test_the_components_seed(django_capture_on_commit_callbacks):
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_work_history(org)
    seed_stock(org)
    with django_capture_on_commit_callbacks(execute=True):
        seed_purchasing(org)
        mail.outbox.clear()
        summary = seed_components(org)
    with django_capture_on_commit_callbacks(execute=True):
        assert seed_components(org) == summary

    mounted = MountingHistory.objects.filter(
        machine__site__organisation=org, removed_at__isnull=True
    ).select_related("work_order_part", "mount_work_order", "replaces__removal_reason")
    assert mounted.count() == 2
    for row in mounted:
        assert row.mount_work_order.base_state == "IN_PROGRESS"
        assert row.replaces.removal_reason.code in {"USURE", "CASSE"}
        issue = row.work_order_part.stock_movements.get(movement_type=MovementType.ISSUE)
        assert issue.work_order == row.mount_work_order
    assert {row.replaces.removal_reason.code for row in mounted} == {"USURE", "CASSE"}
    assert mail.outbox == []
    assert summary == "composants : 2 remplacements"
