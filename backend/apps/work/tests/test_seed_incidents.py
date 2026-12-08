"""Jeu de démonstration du lot 23.2 : trois incidents sur des OT (ouvert, analysé, clos)."""

import pytest

from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people
from apps.work.models import SafetyIncident
from apps.work.seed import seed_work
from apps.work.seed_incidents import seed_incidents

pytestmark = pytest.mark.django_db


def test_seed_incidents_twice():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_assets, seed_people, seed_work):
        seeder(org)
    summary = seed_incidents(org)
    assert summary == "incidents : 3"
    assert seed_incidents(org) == "incidents : déjà présents"
    rows = SafetyIncident.objects.filter(organisation=org)
    assert sorted(rows.values_list("status", flat=True)) == ["ANALYSED", "CLOSED", "OPEN"]
    assert all(row.work_order_id for row in rows)
    assert all(row.involved.exists() for row in rows)
