"""Jeu de démonstration du lot 19.1 : trois plans d'usine calibrés, machines placées."""

import pytest

from apps.assets.models import Asset, AssetPosition, NodeType
from apps.assets.seed import seed_assets
from apps.assets.seed_floor_plans import seed_floor_plans
from apps.core.models import Site
from apps.core.seed import seed_core
from apps.inventory.models import Warehouse
from apps.locations.models import FloorPlan, PlanZone, SafetyPoint
from apps.locations.seed import seed_locations
from apps.work.models import MachineIsolationPoint
from apps.work.seed_machine_safety import seed_machine_safety

pytestmark = pytest.mark.django_db


def test_the_floor_plan_seed():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_assets(org)
    seed_machine_safety(org)
    Warehouse.objects.create(
        site=Site.objects.get(organisation=org, code="SFX"), code="MAG-SFX", name="Central"
    )
    summary = seed_floor_plans(org)
    assert seed_floor_plans(org) == summary
    plans = FloorPlan.objects.filter(site__organisation=org)
    assert sorted(plans.values_list("location__code", flat=True)) == ["A-N0", "B-N0", "C-N0"]
    assert all(plan.is_calibrated and plan.width_px == 1600 for plan in plans)
    assert PlanZone.objects.filter(floor_plan__in=plans, zone_type="ATEX", atex_zone="2").exists()
    # Toutes les machines en activité d'un bâtiment sont placées.
    placed = AssetPosition.objects.filter(floor_plan__in=plans, valid_to__isnull=True)
    expected = Asset.objects.filter(
        site__organisation=org, node_type=NodeType.MACHINE, location__isnull=False
    ).exclude(status="DECOMMISSIONED")
    assert placed.count() == expected.count() >= 30
    assert summary == f"plans d'usine : 3 plans, {placed.count()} machines placées"
    for position in placed.select_related("floor_plan"):
        assert 0 <= position.x_m <= position.floor_plan.width_m
        assert 0 <= position.y_m <= position.floor_plan.height_m
    assert AssetPosition.objects.filter(asset__code="PM-160", valid_to__isnull=False).exists()
    linked = MachineIsolationPoint.objects.filter(
        profile__asset__code="PR-400", safety_point__isnull=False
    )
    assert linked.count() == 3
    assert SafetyPoint.objects.filter(code="VG-6B").get().machine_isolations.count() == 2
    assert Warehouse.objects.get(code="MAG-SFX").floor_plan.location.code == "A-N0"
