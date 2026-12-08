"""Jeu de démonstration du lot 24.2 : feuilles des quatre dernières semaines à Sfax."""

import pytest

from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people
from apps.work.models import Timesheet
from apps.work.seed import seed_work
from apps.work.seed_timesheets import seed_timesheets

pytestmark = pytest.mark.django_db


def test_seed_timesheets_twice():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_assets, seed_people, seed_work):
        seeder(org)
    summary = seed_timesheets(org)
    assert summary.startswith("feuilles de temps : ")
    assert seed_timesheets(org) == "feuilles de temps : déjà présentes"
    sheets = Timesheet.objects.filter(employee__organisation=org)
    assert sheets.values("week_start").distinct().count() == 4
    statuses = set(sheets.values_list("status", flat=True))
    assert {"VALIDATED", "REJECTED", "SUBMITTED"} <= statuses
    rejected = sheets.get(status="REJECTED")
    assert rejected.comment and rejected.validated_by is not None
    assert all(row.week_start.weekday() == 0 for row in sheets)
