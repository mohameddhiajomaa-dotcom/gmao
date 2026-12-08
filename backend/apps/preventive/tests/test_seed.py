"""Jeu de démonstration du préventif (lot 16.1)."""

import pytest
from django.core import mail

from apps.assets.seed import seed_assets, seed_bom
from apps.assets.seed_meters import seed_meters
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.preventive.models import JobPlan, PMPlan, TriggerType
from apps.preventive.seed import seed_preventive
from apps.work.models import WorkOrder

pytestmark = pytest.mark.django_db


def test_the_preventive_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_meters(org)
    mail.outbox.clear()
    summary = seed_preventive(org)
    assert seed_preventive(org) == summary
    assert JobPlan.objects.filter(organisation=org, status="ACTIVE").count() == 20
    plans = PMPlan.objects.filter(site__organisation=org)
    assert plans.count() >= 40
    assert plans.filter(triggers__trigger_type=TriggerType.METER).exists()
    assert all(plan.next_due_date for plan in plans)
    assert WorkOrder.objects.filter(organisation=org, pm_plan__isnull=False).exists()
    assert mail.outbox == []
