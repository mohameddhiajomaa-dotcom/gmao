"""Inventaire d'un article suivi par n° de série (lot 20.1, E74)."""

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import SerialState, SerialUnit
from apps.inventory.services import counts, serials, stock

pytestmark = pytest.mark.django_db


@pytest.fixture
def counted(motor, store, admin):
    stock.receive(motor, store, 3, "1800", user=None, serial_numbers=["SN-1", "SN-2", "SN-3"])
    return counts.create_count(
        store, mode="ON_DEMAND", selection={"items": [str(motor.pk)]}, user=admin
    )


def _line(count):
    return count.lines.get()


def test_count_serial_requires_numbers(counted, admin):
    with pytest.raises(ValidationError):
        counts.record(_line(counted), counted_qty=3, user=admin)


def test_count_serial_missing_and_found(counted, motor, store, admin):
    lost = SerialUnit.objects.get(item=motor, serial_number="SN-3")
    stock.adjust(motor, store, -1, user=None, comment="Perdu", serial_units=[lost])
    stock.receive(motor, store, 1, "1800", user=None, serial_numbers=["SN-4"])  # après création
    line = counts.record(_line(counted), counted_serials="sn-1\nSN-3\nSN-8", user=admin)
    assert (line.counted_qty, line.expected_qty) == (3, 3)
    assert line.expected_serials == ["SN-1", "SN-2", "SN-4"]
    counts.finish(counted, user=admin)
    counts.validate(counted, user=admin)
    state = dict(SerialUnit.objects.filter(item=motor).values_list("serial_number", "state"))
    assert state == {
        "SN-1": SerialState.IN_STOCK,
        "SN-2": SerialState.MISSING,
        "SN-3": SerialState.IN_STOCK,
        "SN-4": SerialState.MISSING,
        "SN-8": SerialState.IN_STOCK,
    }
    assert serials.in_stock_count(motor, store) == stock.line_for(motor, store).qty_on_hand == 3


def test_count_serial_conflict_blocks_validation(counted, motor, store, annex, admin):
    stock.receive(motor, annex, 1, "1800", user=None, serial_numbers=["SN-9"])
    counts.record(_line(counted), counted_serials=["SN-1", "SN-2", "SN-3", "SN-9"], user=admin)
    counts.finish(counted, user=admin)
    with pytest.raises(BusinessRuleError) as error:
        counts.validate(counted, user=admin)
    assert "SN-9 (en stock)" in str(error.value)
    assert SerialUnit.objects.get(serial_number="SN-9").warehouse_id == annex.pk
