"""Jeu de démonstration du lot 22.1 : AMDEC de la presse PM-160, de son moteur et du type Moteur."""

import pytest

from apps.assets.seed import seed_assets, seed_bom, seed_templates
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people
from apps.preventive.seed import seed_preventive
from apps.reliability.models import Fmea, FmeaLine
from apps.reliability.seed import seed_reliability

pytestmark = pytest.mark.django_db


def test_seed_reliability_twice():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_templates, seed_bom, seed_people):
        seeder(org)
    seed_preventive(org)
    summary = seed_reliability(org)
    assert summary.startswith("AMDEC : 4")
    assert seed_reliability(org) == "AMDEC : déjà présentes"
    press = Fmea.objects.filter(asset__code="PM-160")
    assert sorted(press.values_list("revision", "status")) == [(1, "VALIDATED"), (2, "DRAFT")]
    validated = press.get(status="VALIDATED")
    lines = FmeaLine.objects.filter(fmea=validated)
    assert lines.count() >= 8
    assert lines.filter(pm_plan__isnull=False).count() == 2
    assert lines.filter(action_status="TODO", action_due_on__isnull=False).exists()
    assert Fmea.objects.filter(asset__code="PM-160-GM01-M1", status="DRAFT").exists()
    assert Fmea.objects.filter(asset_class__code="MOT", status="VALIDATED").exists()
