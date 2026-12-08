"""Pose et dépose d'unités sérialisées (règle 5, lot 20.1, E74), usage par unité (D17)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.assets.models import Asset, Meter, MountingHistory
from apps.assets.services import meters, serial_mounting
from apps.core.models import EventType, Notification
from apps.inventory.models import SerialCondition, SerialState, SerialUnit
from apps.inventory.services import items, serials, stock
from apps.work.models import WorkOrderPart
from apps.work.services import components

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def serial_motor(motor, store):
    items.update_item(motor, tracking="SERIAL", is_repairable=True)
    stock.receive(motor, store, D(3), D("100"), user=None, serial_numbers=["S-1", "S-2", "S-3"])
    return motor


@pytest.fixture
def unit(serial_motor):
    return SerialUnit.objects.get(item=serial_motor, serial_number="S-1")


@pytest.fixture
def hours(fitted):
    Asset.objects.filter(pk=fitted.pk).update(
        expected_life_value=D("1000"), expected_life_unit="HOURS"
    )
    fitted.refresh_from_db()
    return fitted


def replace(work_order, user, component, reason, **fields):
    return components.replace_component(
        work_order, user=user, component=component, removal_reason=reason, **fields
    )


def test_replace_with_serial_unit_mounts_it(
    running, manager_user, fitted, serial_motor, unit, store, breakage, machine
):
    mounted = replace(
        running,
        manager_user,
        fitted,
        breakage,
        serial_unit=unit,
        removed_serial_number="OLD-7",
        removed_unit_destination="SCRAP",
    )
    unit.refresh_from_db()
    assert (unit.state, unit.warehouse_id, unit.usage_unit) == (SerialState.MOUNTED, None, "")
    assert mounted.serial_unit == unit
    assert (
        serials.in_stock_count(serial_motor, store)
        == stock.line_for(serial_motor, store).qty_on_hand
        == 2
    )
    part = WorkOrderPart.objects.get(work_order=running, item=serial_motor)
    assert part.cost == D("100.000")
    event = unit.events.order_by("-at", "-created_at").first()
    assert (event.event_type, event.machine, event.component, event.work_order) == (
        "MOUNTED",
        machine,
        fitted,
        running,
    )
    old = SerialUnit.objects.get(item=serial_motor, serial_number="OLD-7")
    assert old.state == SerialState.SCRAPPED
    assert mounted.replaces.serial_unit == old
    assert mounted.replaces.removal_destination == "SCRAP"


def test_replace_serial_requires_unit(running, manager_user, fitted, serial_motor, breakage):
    with pytest.raises(ValidationError) as error:
        replace(running, manager_user, fitted, breakage, removed_unit_destination="SCRAP")
    assert "serial_unit" in error.value.message_dict
    assert not MountingHistory.objects.exists()


def test_replace_serial_unit_must_be_in_the_chosen_warehouse(
    running, manager_user, fitted, serial_motor, unit, breakage, site
):
    from apps.inventory.models import Warehouse
    from apps.inventory.services import warehouses

    other = warehouses.save_warehouse(Warehouse(site=site, code="MAG-2", name="Annexe"), user=None)
    with pytest.raises(ValidationError) as error:
        replace(
            running,
            manager_user,
            fitted,
            breakage,
            serial_unit=unit,
            warehouse=other,
            removed_unit_destination="SCRAP",
        )
    assert "serial_unit" in error.value.message_dict or "serial_units" in error.value.message_dict


def test_removed_unit_to_repair(
    running, make_wo, move, manager_user, fitted, serial_motor, unit, breakage
):
    replace(
        running,
        manager_user,
        fitted,
        breakage,
        serial_unit=unit,
        removed_serial_number="OLD-7",
        removed_unit_destination="SCRAP",
    )
    second = SerialUnit.objects.get(item=serial_motor, serial_number="S-2")
    mounted = replace(
        running,
        manager_user,
        fitted,
        breakage,
        serial_unit=second,
        removed_unit_destination="REPAIR",
    )
    unit.refresh_from_db()
    assert (unit.state, mounted.replaces.serial_unit) == (SerialState.REMOVED, unit)
    assert [e.event_type for e in unit.events.order_by("at", "created_at")] == [
        "RECEIVED",
        "MOUNTED",
        "REMOVED",
    ]


def test_removed_unit_to_stock_no_credit_to_work_order(
    running, manager_user, fitted, serial_motor, unit, store, breakage
):
    replace(
        running,
        manager_user,
        fitted,
        breakage,
        serial_unit=unit,
        removed_serial_number="OLD-7",
        removed_unit_destination="STOCK",
    )
    old = SerialUnit.objects.get(item=serial_motor, serial_number="OLD-7")
    assert (old.state, old.warehouse_id, old.condition) == (
        SerialState.IN_STOCK,
        store.pk,
        SerialCondition.USED,
    )
    line = stock.line_for(serial_motor, store)
    assert line.qty_on_hand == 3 == serials.in_stock_count(serial_motor, store)
    part = WorkOrderPart.objects.get(work_order=running, item=serial_motor)
    assert (part.quantity_used, part.cost) == (D(1), D("100.000"))


def test_removed_unknown_unit_needs_number(
    running, manager_user, fitted, serial_motor, unit, breakage
):
    for destination in ("STOCK", "REPAIR"):
        with pytest.raises(ValidationError) as error:
            replace(
                running,
                manager_user,
                fitted,
                breakage,
                serial_unit=unit,
                removed_unit_destination=destination,
            )
        assert "removed_serial_number" in error.value.message_dict
    with pytest.raises(ValidationError) as error:
        replace(running, manager_user, fitted, breakage, serial_unit=unit)
    assert "removed_unit_destination" in error.value.message_dict
    unit.refresh_from_db()
    assert unit.state == SerialState.IN_STOCK


def test_non_serial_replacement_unchanged(running, manager_user, fitted, motor, in_stock, breakage):
    mounted = replace(running, manager_user, fitted, breakage)
    assert mounted.serial_unit is None
    assert mounted.usage_at_mount == 0


def test_used_unit_carries_its_usage(running, manager_user, hours, serial_motor, unit, breakage):
    SerialUnit.objects.filter(pk=unit.pk).update(
        usage_since_repair=D("950"), cumulative_usage=D("4000"), condition="USED"
    )
    mounted = replace(
        running,
        manager_user,
        hours,
        breakage,
        serial_unit=unit,
        removed_serial_number="OLD-7",
        removed_unit_destination="SCRAP",
    )
    hours.refresh_from_db()
    assert hours.usage_since_install == D("950")
    assert mounted.usage_at_mount == D("950")
    assert Notification.objects.filter(event_type=EventType.COMPONENT_LIFE).exists()


def test_meter_reading_adds_usage_to_mounted_unit(
    running, manager_user, hours, serial_motor, unit, breakage, machine
):
    replace(
        running,
        manager_user,
        hours,
        breakage,
        serial_unit=unit,
        removed_serial_number="OLD-7",
        removed_unit_destination="SCRAP",
    )
    counter = meters.save_meter(
        Meter(asset=machine, code="H", name="H", meter_type="RUNNING_HOURS")
    )
    start = timezone.now() - timedelta(days=2)
    meters.add_reading(counter, value=D(100), read_at=start)
    meters.add_reading(counter, value=D(160), read_at=start + timedelta(days=1))
    unit.refresh_from_db()
    assert (unit.cumulative_usage, unit.usage_since_repair, unit.usage_unit) == (
        D(60),
        D(60),
        "HOURS",
    )
    second = SerialUnit.objects.get(item=serial_motor, serial_number="S-2")
    mounted = replace(
        running,
        manager_user,
        hours,
        breakage,
        serial_unit=second,
        removed_unit_destination="REPAIR",
    )
    assert mounted.replaces.usage == D(60)


def test_declare_mounted_unit(fitted, serial_motor, manager_user, machine):
    declared = serial_mounting.declare(
        fitted,
        user=manager_user,
        serial_number="m-42",
        cumulative_usage=D("1200"),
        usage_since_repair=D("300"),
    )
    assert (declared.serial_number, declared.state, declared.condition) == (
        "M-42",
        SerialState.MOUNTED,
        SerialCondition.USED,
    )
    open_mounting = MountingHistory.objects.get(asset=fitted, removed_at__isnull=True)
    assert open_mounting.serial_unit == declared
    assert open_mounting.machine == machine
    fitted.refresh_from_db()
    assert fitted.usage_since_install == D("300")
    with pytest.raises(ValidationError):  # déjà une unité montée
        serial_mounting.declare(fitted, user=manager_user, serial_number="M-43")


def test_declare_refused_for_plain_spare_item(fitted, motor, manager_user):
    with pytest.raises(ValidationError):
        serial_mounting.declare(fitted, user=manager_user, serial_number="M-1")
