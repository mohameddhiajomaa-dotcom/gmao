"""Unités sérialisées dans les chemins du stock (lot 20.1, E74)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import (
    ItemStock,
    SerialCondition,
    SerialState,
    SerialUnit,
    StockMovement,
)
from apps.inventory.services import items, serials, stock

pytestmark = pytest.mark.django_db
D = Decimal


def assert_invariant(item, *, movements=True):
    """Dans chaque magasin : unités en stock = physique ; chaque mouvement porte ses unités (pas
    ceux d'avant une reprise du stock)."""
    for line in ItemStock.objects.filter(item=item):
        assert serials.in_stock_count(item, line.warehouse) == line.qty_on_hand, line.warehouse
    if not movements:
        return
    for movement in StockMovement.objects.filter(item_stock__item=item):
        assert movement.serial_units.count() == abs(movement.quantity), movement.movement_type


def units(item, *numbers):
    return list(SerialUnit.objects.filter(item=item, serial_number__in=numbers))


@pytest.fixture
def three(motor, store):
    stock.receive(motor, store, 3, "1800", user=None, serial_numbers=["SN-1", "sn-2", "SN-3"])
    return motor


@pytest.fixture
def removed(three):
    """Unité déposée d'une machine (état « déposée »)."""
    return serials.create_unit(
        three, "SN-9", state=SerialState.REMOVED, event_type="DECLARED", user=None
    )


def _receive(item, store, annex, scrap_reason):
    stock.receive(item, store, 2, "1900", user=None, serial_numbers="SN-4\nSN-5")


def _transfer(item, store, annex, scrap_reason):
    stock.transfer(item, store, annex, 2, user=None, serial_units=units(item, "SN-1", "SN-2"))


def _adjust_less(item, store, annex, scrap_reason):
    stock.adjust(item, store, -1, user=None, comment="Inventaire", serial_units=units(item, "SN-3"))


def _adjust_more(item, store, annex, scrap_reason):
    stock.adjust(item, store, 1, user=None, comment="Trouvé", serial_numbers=["SN-7"])


def _scrap(item, store, annex, scrap_reason):
    stock.scrap(item, store, 1, user=None, reason=scrap_reason, serial_units=units(item, "SN-1"))


def _return_to_supplier(item, store, annex, scrap_reason):
    stock.return_to_supplier(item, store, 1, user=None, serial_units=units(item, "SN-2"))


def _return_removed(item, store, annex, scrap_reason):
    stock.return_to_stock(item, store, 1, "1800", user=None, serial_units=units(item, "SN-9"))


@pytest.mark.parametrize(
    "operation",
    [
        _receive,
        _transfer,
        _adjust_less,
        _adjust_more,
        _scrap,
        _return_to_supplier,
        _return_removed,
    ],
)
def test_serial_invariant_every_movement(operation, three, removed, store, annex, scrap_reason):
    operation(three, store, annex, scrap_reason)
    assert_invariant(three)


def test_states_after_each_path(three, removed, store, annex, scrap_reason):
    _transfer(three, store, annex, scrap_reason)
    assert {u.serial_number: u.warehouse_id for u in units(three, "SN-1", "SN-2")} == {
        "SN-1": annex.pk,
        "SN-2": annex.pk,
    }
    _adjust_less(three, store, annex, scrap_reason)
    assert units(three, "SN-3")[0].state == SerialState.MISSING
    _return_removed(three, store, annex, scrap_reason)
    back = units(three, "SN-9")[0]
    assert (back.state, back.condition, back.warehouse_id) == (
        SerialState.IN_STOCK,
        SerialCondition.USED,
        store.pk,
    )
    events = [event.event_type for event in back.events.order_by("at", "created_at")]
    assert events == ["DECLARED", "RETURNED_TO_STOCK"]
    assert_invariant(three)


def test_receive_normalizes_and_records_supplier(three):
    unit = SerialUnit.objects.get(item=three, serial_number="SN-2")
    assert unit.condition == SerialCondition.NEW
    assert unit.events.get().event_type == "RECEIVED"


def test_issue_without_units_refused(three, store, cost_center):
    with pytest.raises(ValidationError) as error:
        stock.issue(three, store, D(1), user=None, cost_center=cost_center)
    assert "Remplacer un composant" in error.value.message_dict["item"][0]
    assert stock.line_for(three, store).qty_on_hand == 3


def test_issue_for_mounting_marks_units_mounted(three, store, work_order, machine):
    unit = units(three, "SN-1")
    result = stock.issue(
        three,
        store,
        D(1),
        user=None,
        work_order=work_order,
        asset=machine,
        serial_units=unit,
        mount_on=(machine, None),
    )
    unit = SerialUnit.objects.get(pk=unit[0].pk)
    assert (unit.state, unit.warehouse_id) == (SerialState.MOUNTED, None)
    assert list(result.movements[0].serial_units.all()) == [unit]
    assert_invariant(three)


def test_receive_requires_one_number_per_unit(motor, store):
    with pytest.raises(ValidationError) as error:
        stock.receive(motor, store, 2, "10", user=None, serial_numbers=["A"])
    assert "1 sur 2" in error.value.message_dict["serial_numbers"][0]
    assert not StockMovement.objects.exists()


def test_receive_duplicate_number_refused(three, store):
    with pytest.raises(ValidationError) as error:
        stock.receive(three, store, 2, "10", user=None, serial_numbers=["X", "x"])
    assert "double" in error.value.message_dict["serial_numbers"][0]
    with pytest.raises(ValidationError) as error:
        stock.receive(three, store, 1, "10", user=None, serial_numbers=["sn-1"])
    assert "SN-1" in error.value.message_dict["serial_numbers"][0]


def test_receive_returned_unit_comes_back(three, store):
    stock.return_to_supplier(three, store, 1, user=None, serial_units=units(three, "SN-1"))
    assert units(three, "SN-1")[0].state == SerialState.RETURNED
    stock.receive(three, store, 1, "1800", user=None, serial_numbers=["SN-1"])
    unit = units(three, "SN-1")[0]
    assert unit.state == SerialState.IN_STOCK
    assert unit.events.count() == 3
    assert_invariant(three)


def test_fractional_quantity_refused(motor, store):
    with pytest.raises(ValidationError) as error:
        stock.receive(motor, store, D("1.5"), "10", user=None, serial_numbers=["A", "B"])
    assert "entière" in error.value.message_dict["quantity"][0]


def test_units_from_another_warehouse_refused(three, store, annex):
    stock.transfer(three, store, annex, 1, user=None, serial_units=units(three, "SN-1"))
    with pytest.raises(ValidationError) as error:
        stock.transfer(three, store, annex, 1, user=None, serial_units=units(three, "SN-1"))
    assert "SN-1" in error.value.message_dict["serial_units"][0]


def test_wrong_unit_count_refused(three, store, annex):
    with pytest.raises(ValidationError):
        stock.transfer(three, store, annex, 2, user=None, serial_units=units(three, "SN-1"))


def test_adjust_negative_marks_missing_and_positive_finds_it(three, store):
    stock.adjust(three, store, -1, user=None, comment="Écart", serial_units=units(three, "SN-1"))
    assert units(three, "SN-1")[0].state == SerialState.MISSING
    stock.adjust(three, store, 1, user=None, comment="Retrouvé", serial_numbers=["SN-1"])
    unit = units(three, "SN-1")[0]
    assert (unit.state, unit.warehouse_id) == (SerialState.IN_STOCK, store.pk)
    assert unit.events.order_by("-at", "-created_at").first().event_type == "FOUND"
    assert_invariant(three)


def test_serial_params_refused_on_plain_item(bearing, store):
    with pytest.raises(ValidationError):
        stock.receive(bearing, store, 1, "5", user=None, serial_numbers=["A"])


def test_tracking_change_refused_with_stock(three, bearing, store):
    with pytest.raises(ValidationError) as error:
        items.update_item(three, tracking="NONE")
    assert "Passer au suivi" in error.value.message_dict["tracking"][0]
    stock.receive(bearing, store, 2, "5", user=None)
    with pytest.raises(ValidationError):
        items.update_item(bearing, tracking="SERIAL")


def test_tracking_change_allowed_without_stock(bearing):
    items.update_item(bearing, tracking="SERIAL")
    bearing.refresh_from_db()
    assert bearing.tracking == "SERIAL"


def test_convert_generates_numbers(bearing, store, annex):
    stock.receive(bearing, store, 2, "5", user=None)
    stock.receive(bearing, annex, 1, "5", user=None)
    created = serials.convert_to_serial(
        bearing, user=None, numbers_by_warehouse={str(annex.pk): ["ab-1"]}
    )
    bearing.refresh_from_db()
    assert bearing.tracking == "SERIAL"
    assert len(created) == 3
    numbers = set(SerialUnit.objects.filter(item=bearing).values_list("serial_number", flat=True))
    assert numbers == {"AB-1", f"{bearing.code}-R0001", f"{bearing.code}-R0002"}
    assert_invariant(bearing, movements=False)
    with pytest.raises(BusinessRuleError):
        serials.convert_to_serial(bearing, user=None)


def test_convert_refuses_too_many_numbers(bearing, store):
    stock.receive(bearing, store, 1, "5", user=None)
    with pytest.raises(ValidationError):
        serials.convert_to_serial(
            bearing, user=None, numbers_by_warehouse={str(store.pk): ["A", "B"]}
        )


def test_lot_items_unchanged(grease, store, cost_center):
    from datetime import date

    stock.receive(grease, store, 5, "12", user=None, lot_number="L1", expires_on=date(2030, 1, 1))
    result = stock.issue(grease, store, D(2), user=None, cost_center=cost_center)
    assert result.served == 2
