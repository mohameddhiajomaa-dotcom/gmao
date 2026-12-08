import io
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.assets.models import AssetPosition
from apps.assets.services import assets, movements, positions, status
from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import Warehouse
from apps.locations import floor_plans
from apps.locations import services as locations

pytestmark = pytest.mark.django_db


def png(width=400, height=200):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return SimpleUploadedFile("plan.png", buffer.getvalue(), "image/png")


@pytest.fixture
def building(site):
    return locations.create_location(
        site=site, code="BAT-A", name="Bâtiment A", location_type="BUILDING"
    )


@pytest.fixture
def placed_line(site, building):
    return locations.create_location(
        site=site, parent=building, code="A-L1", name="Ligne 1", location_type="LINE"
    )


@pytest.fixture
def plan(building, admin):
    plan = floor_plans.create_floor_plan(location=building, name="", upload=png(), user=admin)
    # 400 × 200 px à 0,05 m/px : 20 m × 10 m.
    return floor_plans.calibrate(plan, p1=[0, 0], p2=[300, 0], distance_m="15", user=admin)


@pytest.fixture
def press_a(site, placed_line, press):
    return assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=placed_line,
        asset_class=press,
        code="PR-1",
        name="Presse 1",
        attributes={"force_t": 250},
    )


def test_each_placement_is_kept_in_the_history(press_a, plan, admin):
    first = positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    second = positions.place(
        press_a,
        plan,
        x_m="4.5",
        y_m=3,
        rotation_deg=90,
        width_m=3,
        depth_m=2,
        reason="Réimplantation",
        user=admin,
    )
    first.refresh_from_db()
    assert first.valid_to is not None and second.valid_to is None
    assert (second.x_m, second.rotation_deg, second.width_m) == (Decimal("4.5"), 90, Decimal("3"))
    assert second.reason == "Réimplantation" and second.moved_by == admin
    assert positions.current_position(press_a) == second
    assert AssetPosition.objects.filter(asset=press_a).count() == 2


def test_the_same_position_twice_is_refused(press_a, plan, admin):
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    with pytest.raises(BusinessRuleError):
        positions.place(press_a, plan, x_m="2.000", y_m=3, user=admin)


def test_a_machine_is_placed_inside_the_plan_and_its_building(press_a, plan, admin, site, line):
    with pytest.raises(ValidationError):
        positions.place(press_a, plan, x_m=21, y_m=3, user=admin)  # 20 m de large
    other = assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=line,  # ligne hors du bâtiment A
        asset_class=press_a.asset_class,
        code="PR-2",
        name="Presse 2",
        attributes={"force_t": 100},
    )
    with pytest.raises(ValidationError) as error:
        positions.place(other, plan, x_m=1, y_m=1, user=admin)
    assert "floor_plan" in error.value.message_dict


def test_an_uncalibrated_plan_refuses_placement(press_a, building, admin, site):
    floor = locations.create_location(
        site=site, parent=building, code="A-N1", name="Niveau 1", location_type="FLOOR"
    )
    upstairs = locations.create_location(
        site=site, parent=floor, code="A-N1-L", name="Ligne haute", location_type="LINE"
    )
    movements.move_asset(press_a, location=upstairs, user=admin)
    plan = floor_plans.create_floor_plan(location=floor, name="", upload=png(), user=admin)
    with pytest.raises(BusinessRuleError):
        positions.place(press_a, plan, x_m=1, y_m=1, user=admin)


def test_a_decommissioned_machine_is_not_placed(press_a, plan, admin):
    status.change_status(press_a, "DECOMMISSIONED", "Réforme", user=admin)
    press_a.refresh_from_db()
    with pytest.raises(BusinessRuleError):
        positions.place(press_a, plan, x_m=1, y_m=1, user=admin)


def test_leaving_the_building_closes_the_position(press_a, plan, admin, site, building, line):
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    other_line = locations.create_location(
        site=site, parent=building, code="A-L2", name="Ligne 2", location_type="LINE"
    )
    movements.move_asset(press_a, location=other_line, user=admin)
    assert positions.current_position(press_a) is not None  # même bâtiment
    movements.move_asset(press_a, location=line, user=admin)
    assert positions.current_position(press_a) is None


def test_remove_closes_the_position(press_a, plan, admin):
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    positions.remove(press_a, user=admin)
    assert positions.current_position(press_a) is None
    with pytest.raises(BusinessRuleError):
        positions.remove(press_a, user=admin)


def test_a_warehouse_is_placed_on_its_site_plan(plan, site, admin):
    warehouse = Warehouse.objects.create(site=site, code="MAG-A", name="Magasin A")
    positions.place_warehouse(warehouse, plan, x_m=5, y_m=5, user=admin)
    warehouse.refresh_from_db()
    assert (warehouse.floor_plan, warehouse.x_m) == (plan, Decimal("5"))
    positions.place_warehouse(warehouse, None, user=admin)
    warehouse.refresh_from_db()
    assert warehouse.floor_plan is None and warehouse.x_m is None
