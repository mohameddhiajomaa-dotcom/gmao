from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import ItemStock, Lot, StockMovement, StockoutEvent
from apps.inventory.services import stock, warehouses

pytestmark = pytest.mark.django_db
D = Decimal
RULE_7 = "Imputez la sortie à un OT et une machine, ou à un centre de coût."


def receive(item, warehouse, quantity, cost, **fields):
    return stock.receive(item, warehouse, D(quantity), D(cost), user=None, **fields)


@pytest.fixture
def twenty(bearing, store):
    receive(bearing, store, 10, "5")
    receive(bearing, store, 10, "7")
    return stock.line_for(bearing, store)


def test_cump_on_receipts(twenty):
    assert twenty.qty_on_hand == 20
    assert twenty.average_cost == D("6.0000")
    assert twenty.value == D("120.000")
    last = twenty.movements.order_by("-performed_at", "-created_at").first()
    assert (last.qty_after, last.average_cost_after) == (20, D("6.0000"))


def test_receipt_on_an_empty_stock_takes_its_price(bearing, store, twenty, cost_center):
    stock.issue(bearing, store, D(20), user=None, cost_center=cost_center)
    receive(bearing, store, 5, "9")
    assert stock.line_for(bearing, store).average_cost == D("9.0000")


def test_issue_keeps_the_cump(bearing, store, twenty, cost_center):
    result = stock.issue(bearing, store, D(4), user=None, cost_center=cost_center)
    line = stock.line_for(bearing, store)
    assert (line.qty_on_hand, line.average_cost) == (16, D("6.0000"))
    [movement] = result.movements
    assert (movement.quantity, movement.unit_cost, movement.total_cost) == (
        -4,
        D("6.0000"),
        D("-24.000"),
    )
    assert movement.movement_type == "ISSUE"
    assert line.last_issue_at is not None


def test_rule_07_issue_requires_imputation(
    bearing, store, twenty, cost_center, work_order, machine
):
    with pytest.raises(ValidationError) as error:
        stock.issue(bearing, store, D(1), user=None)
    assert RULE_7 in str(error.value)
    with pytest.raises(ValidationError):
        stock.issue(bearing, store, D(1), user=None, work_order=work_order)  # sans machine
    stock.issue(bearing, store, D(1), user=None, cost_center=cost_center)
    stock.issue(bearing, store, D(1), user=None, work_order=work_order, asset=machine)
    assert stock.line_for(bearing, store).qty_on_hand == 18


def test_partial_issue_creates_a_stockout(bearing, store, twenty, cost_center):
    stock.issue(bearing, store, D(4), user=None, cost_center=cost_center)
    result = stock.issue(bearing, store, D(30), user=None, cost_center=cost_center)
    assert (result.served, result.shortfall) == (16, 14)
    assert (result.stockout.requested_qty, result.stockout.available_qty) == (30, 16)
    assert stock.line_for(bearing, store).qty_on_hand == 0


def test_nothing_available_records_only_the_stockout(bearing, store, cost_center):
    result = stock.issue(bearing, store, D(5), user=None, cost_center=cost_center)
    assert (result.served, result.shortfall, result.movements) == (0, 5, [])
    assert StockoutEvent.objects.count() == 1
    assert not StockMovement.objects.exists()


def test_a_reserved_quantity_stays_for_its_work_order(bearing, store, twenty, cost_center):
    ItemStock.objects.filter(pk=twenty.pk).update(qty_reserved=D(10))
    other = stock.issue(bearing, store, D(15), user=None, cost_center=cost_center)
    assert other.served == 10
    mine = stock.issue(
        bearing, store, D(10), user=None, cost_center=cost_center, reserved_for_this=D(10)
    )
    assert mine.served == 10
    line = stock.line_for(bearing, store)
    assert (line.qty_on_hand, line.qty_reserved) == (0, 0)


@pytest.mark.django_db(transaction=True)
def test_concurrent_issues_never_go_below_zero(bearing, store, cost_center):
    receive(bearing, store, 16, "5")

    def take(_):
        try:
            return stock.issue(bearing, store, D(10), user=None, cost_center=cost_center).served
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        served = sorted(pool.map(take, range(2)))
    assert served == [6, 10]
    assert stock.line_for(bearing, store).qty_on_hand == 0


def test_transfer_moves_the_cost(bearing, store, annex, twenty):
    out, arrival = stock.transfer(bearing, store, annex, D(5), user=None)
    assert out.transfer_group == arrival.transfer_group
    assert (out.quantity, arrival.quantity) == (-5, 5)
    target = stock.line_for(bearing, annex)
    assert (target.qty_on_hand, target.average_cost) == (5, D("6.0000"))
    assert stock.line_for(bearing, store).qty_on_hand == 15


def test_transfer_beyond_the_available_refused(bearing, store, annex, twenty):
    with pytest.raises(ValidationError) as error:
        stock.transfer(bearing, store, annex, D(25), user=None)
    assert "Stock insuffisant (disponible : 20)." in str(error.value)


def test_positive_adjustment_without_cump_uses_the_reference_cost(bearing, store):
    movement = stock.adjust(bearing, store, D(3), user=None, comment="Trouvé à l'inventaire")
    assert movement.unit_cost == D("5.0000")
    assert stock.line_for(bearing, store).average_cost == D("5.0000")


def test_adjustment_needs_a_comment(bearing, store):
    with pytest.raises(ValidationError) as error:
        stock.adjust(bearing, store, D(3), user=None, comment="")
    assert "comment" in error.value.message_dict


def test_scrap_needs_a_reason(bearing, store, twenty, scrap_reason):
    with pytest.raises(ValidationError) as error:
        stock.scrap(bearing, store, D(2), user=None, reason=None)
    assert error.value.message_dict["reason"] == ["Motif obligatoire."]
    movement = stock.scrap(bearing, store, D(2), user=None, reason=scrap_reason)
    assert (movement.movement_type, movement.quantity) == ("SCRAP", -2)


def test_a_lot_tracked_item_needs_a_lot_and_an_expiry(grease, store):
    with pytest.raises(ValidationError) as error:
        receive(grease, store, 5, "12")
    assert "lot_number" in error.value.message_dict
    with pytest.raises(ValidationError) as error:
        receive(grease, store, 5, "12", lot_number="L1")
    assert "expires_on" in error.value.message_dict


def test_issue_takes_the_lot_that_expires_first(grease, store, cost_center):
    today = timezone.localdate()
    receive(grease, store, 5, "12", lot_number="late", expires_on=today + timedelta(days=60))
    receive(grease, store, 5, "12", lot_number="early", expires_on=today + timedelta(days=30))
    result = stock.issue(grease, store, D(7), user=None, cost_center=cost_center)
    assert [(m.lot.number, m.quantity) for m in result.movements] == [("EARLY", -5), ("LATE", -2)]


def test_an_expired_lot_is_skipped_and_refused(grease, store, cost_center):
    today = timezone.localdate()
    receive(grease, store, 5, "12", lot_number="old", expires_on=today + timedelta(days=10))
    receive(grease, store, 5, "12", lot_number="new", expires_on=today + timedelta(days=90))
    old = Lot.objects.get(number="OLD")
    Lot.objects.filter(pk=old.pk).update(expires_on=today - timedelta(days=1))
    result = stock.issue(grease, store, D(3), user=None, cost_center=cost_center)
    assert [m.lot.number for m in result.movements] == ["NEW"]
    with pytest.raises(ValidationError) as error:
        stock.issue(
            grease, store, D(1), user=None, cost_center=cost_center, lot=Lot.objects.get(pk=old.pk)
        )
    assert error.value.message_dict["lot"] == ["Lot périmé."]


def test_a_movement_cannot_be_changed(twenty):
    movement = twenty.movements.first()
    movement.comment = "modifié"
    with pytest.raises(ValueError):
        movement.save()


def test_a_warehouse_with_stock_is_not_deleted(store, twenty):
    with pytest.raises(BusinessRuleError):
        warehouses.delete_warehouse(store, user=None)
