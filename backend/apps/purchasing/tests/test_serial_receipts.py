"""Réception et non-conformités d'un article suivi par n° de série (lot 20.1, E74)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.inventory.models import SerialState, SerialUnit
from apps.inventory.services import items, stock
from apps.purchasing.services import nonconformities, receipts

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def serial_order(sent_order, bearing):
    items.update_item(bearing, tracking="SERIAL")
    return sent_order


def receive(order, user, received, accepted=None, **extra):
    line = order.lines.get()
    accepted = received if accepted is None else accepted
    return receipts.receive(
        order,
        user=user,
        lines=[
            {
                "line": line,
                "quantity_received": D(received),
                "quantity_accepted": D(accepted),
                **extra,
            }
        ],
    )


def test_receipt_serial_numbers_create_units(serial_order, storekeeper, bearing, store, local):
    receipt = receive(serial_order, storekeeper, "2", serial_numbers=["a-1", "A-2"])
    line = receipt.lines.get()
    assert line.serial_numbers == ["A-1", "A-2"]
    units = SerialUnit.objects.filter(item=bearing).order_by("serial_number")
    assert [(u.serial_number, u.state, u.warehouse_id, u.supplier_id) for u in units] == [
        ("A-1", SerialState.IN_STOCK, store.pk, local.pk),
        ("A-2", SerialState.IN_STOCK, store.pk, local.pk),
    ]
    assert set(line.stock_movement.serial_units.all()) == set(units)


def test_receipt_wrong_count_refused(serial_order, storekeeper, bearing):
    with pytest.raises(ValidationError) as error:
        receive(serial_order, storekeeper, "2", serial_numbers=["A-1"])
    assert "lines.0.serial_numbers" in error.value.message_dict
    assert not SerialUnit.objects.filter(item=bearing).exists()


def test_nc_return_picks_units(serial_order, storekeeper, bearing, store):
    receipt = receive(serial_order, storekeeper, "2", serial_numbers=["A-1", "A-2"])
    nc = nonconformities.declare(
        receipt.lines.get(), nc_type="DAMAGED", quantity=D(1), description="Choc", user=storekeeper
    )
    with pytest.raises(ValidationError) as error:  # 2 unités reçues pour 1 retour : à choisir
        nonconformities.record_return(nc, user=storekeeper)
    assert "serial_units" in error.value.message_dict
    unit = SerialUnit.objects.get(item=bearing, serial_number="A-2")
    nonconformities.record_return(nc, user=storekeeper, serial_units=[unit])
    unit.refresh_from_db()
    assert unit.state == SerialState.RETURNED
    assert stock.line_for(bearing, store).qty_on_hand == 1


def test_nc_derogation_needs_serial_numbers(serial_order, storekeeper, buyer, bearing):
    receive(
        serial_order,
        storekeeper,
        "2",
        "1",
        serial_numbers=["A-1"],
        nc_type="QUALITY",
        nc_description="Rayure",
    )
    nc = serial_order.nonconformities.get()
    with pytest.raises(ValidationError):
        nonconformities.close(nc, user=buyer, resolution="ACCEPTED_WITH_DEROGATION")
    nonconformities.close(
        nc, user=buyer, resolution="ACCEPTED_WITH_DEROGATION", serial_numbers=["A-2"]
    )
    assert SerialUnit.objects.filter(item=bearing, state=SerialState.IN_STOCK).count() == 2
