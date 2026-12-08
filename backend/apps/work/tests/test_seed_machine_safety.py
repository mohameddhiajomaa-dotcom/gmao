"""Jeu de démonstration du bloc 3.1 : sécurité de six machines."""

import pytest

from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations
from apps.work.models import MachineSafetyProfile
from apps.work.seed_machine_safety import seed_machine_safety

pytestmark = pytest.mark.django_db


def test_the_machine_safety_seed():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_assets(org)
    summary = seed_machine_safety(org)
    assert seed_machine_safety(org) == summary == "sécurité des machines : 6 fiches"
    press = MachineSafetyProfile.objects.get(asset__code="PR-400", asset__site__organisation=org)
    assert [point.energy_type for point in press.isolation_points.all()] == [
        "ELECTRICAL",
        "HYDRAULIC",
        "PNEUMATIC",
    ]
    assert press.ppe.count() >= 3 and press.hazards.filter(code="ECRASEMENT").exists()
    oven = MachineSafetyProfile.objects.get(asset__code="FO-02", asset__site__organisation=org)
    assert oven.requires_permit and oven.permit_type == "HOT_WORK"
