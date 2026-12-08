"""Jeu de démonstration du bloc 3.2 : marges, outillage, correctif dans la fenêtre."""

import pytest
from django.core import mail

from apps.assets.seed import seed_assets, seed_bom
from apps.assets.seed_meters import seed_meters
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.preventive.models import JobPlanTask, PMPlan
from apps.preventive.seed import seed_preventive
from apps.preventive.seed_opportunity import seed_opportunity
from apps.work.seed import seed_work

pytestmark = pytest.mark.django_db


def test_the_opportunity_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)  # ordre du jeu réel : les OT de démonstration avant le préventif
    seed_meters(org)
    seed_preventive(org)
    mail.outbox.clear()
    summary = seed_opportunity(org)
    assert seed_opportunity(org) == summary
    monthly = PMPlan.objects.filter(
        site__organisation=org, triggers__interval_unit="MONTH", triggers__interval_value=1
    )
    assert monthly.exists() and set(monthly.values_list("opportunity_days", flat=True)) == {2}
    assert JobPlanTask.objects.filter(job_plan__organisation=org, tool__isnull=False).exists()
    assert not JobPlanTask.objects.filter(
        job_plan__organisation=org, priority__isnull=True
    ).exists()
    assert "0 OT correctifs" not in summary
    assert mail.outbox == []
