"""Routes, plans des modèles et 18 mois d'OT préventifs de démonstration (lot 16.2)."""

import pytest
from django.core import mail
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom, seed_templates
from apps.assets.seed_meters import seed_meters
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.preventive.models import InspectionRoute, PMPlan, TemplatePmPlan
from apps.preventive.seed import seed_preventive
from apps.preventive.seed_history import seed_preventive_history
from apps.preventive.services import forecast
from apps.work.models import WorkOrder

pytestmark = pytest.mark.django_db


def test_the_preventive_history_seed():
    org = seed_core("Demo-2026!")
    for seeder in (
        seed_locations,
        seed_items,
        seed_assets,
        seed_templates,
        seed_bom,
        seed_people,
        seed_rates,
    ):
        seeder(org)
    seed_meters(org)
    seed_preventive(org)
    mail.outbox.clear()
    summary = seed_preventive_history(org)
    assert seed_preventive_history(org) == summary
    assert InspectionRoute.objects.filter(site__organisation=org).count() == 2
    assert PMPlan.objects.filter(site__organisation=org, route__isnull=False).count() == 2
    assert TemplatePmPlan.objects.filter(template__organisation=org).count() >= 3
    today = timezone.localdate()
    history = WorkOrder.objects.filter(
        organisation=org, pm_plan__isnull=False, pm_due_date__lt=today
    )
    assert history.count() >= 200
    assert history.filter(base_state="CLOSED").count() >= 180
    assert history.filter(base_state="CANCELLED").exists()
    assert WorkOrder.objects.filter(organisation=org).count() >= 280
    start = today.replace(day=1)
    year = forecast.forecast(
        PMPlan.objects.filter(site__organisation=org),
        start=forecast.schedule.add_months(start, -11),
    )
    assert 80 <= year["summary"]["rate"] <= 95
    assert mail.outbox == []
