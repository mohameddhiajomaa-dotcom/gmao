"""Jeu de démonstration du planning (lot 17.2)."""

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.models import Site, User
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.people.seed_calendars import seed_calendars
from apps.people.seed_certifications import seed_certifications
from apps.people.seed_skills import seed_skills
from apps.work.models import WorkOrderAssignment
from apps.work.seed import seed_work
from apps.work.seed_planning import seed_planning
from apps.work.services import planning

pytestmark = pytest.mark.django_db


def test_the_planning_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_calendars(org)
    seed_skills(org)
    seed_certifications(org)
    mail.outbox.clear()
    summary = seed_planning(org)
    assert seed_planning(org) == summary
    today = timezone.localdate()
    monday = today - timedelta(days=today.weekday())
    planned = WorkOrderAssignment.objects.filter(
        work_order__organisation=org,
        scheduled_start__date__gte=monday,
        scheduled_start__date__lt=monday + timedelta(days=14),
    )
    assert planned.count() >= 2  # enchaînement réduit : 4 OT au backlog, la moitié planifiée
    planner = User.objects.get(email="methodes@demo.gmao")
    sfx = Site.objects.get(organisation=org, code="SFX")
    assert planning.backlog(planner, site_id=sfx.pk)
    assert planning.to_reassign(planner, site_id=sfx.pk)
    assert mail.outbox == []
