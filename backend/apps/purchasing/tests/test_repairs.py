"""Réparations des unités sérialisées (lot 20.2, E75) : interne par OT, externe par BC."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import (
    ReplenishmentPolicy,
    SerialUnit,
    StockMovement,
)
from apps.inventory.services import replenishment, serials, stock
from apps.purchasing.models import PurchaseRequest, ReceiptLine
from apps.purchasing.services import auto_requests, orders, receipts
from apps.work.models import BaseState, ComponentRepair, RepairStatus, WorkOrder
from apps.work.services import repairs

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("workshop")]
D = Decimal


def cump(item, warehouse):
    return stock.line_for(item, warehouse).average_cost


def test_internal_repair_from_removed_unit(removed, motor, store, manager, component):
    repair = repairs.send(
        removed, user=manager, repair_type="INTERNAL", warehouse=store, failure_description="HS"
    )
    removed.refresh_from_db()
    assert (removed.state, repair.status, repair.origin_state) == (
        "IN_REPAIR",
        "IN_REPAIR",
        "REMOVED",
    )
    assert repair.code.startswith("REP-")
    work_order = repair.work_order
    assert (work_order.asset, work_order.wo_type.system_category) == (component, "REPAIR")
    assert stock.line_for(motor, store).qty_in_repair == 1
    with pytest.raises(BusinessRuleError):  # OT pas terminé
        repairs.close(repair, user=manager, result="REPAIRED")
    WorkOrder.objects.filter(pk=work_order.pk).update(
        base_state=BaseState.COMPLETED, total_cost=D("245.500")
    )
    before = cump(motor, store)
    repairs.close(repair, user=manager, result="REPAIRED", diagnosis="Rebobiné")
    repair.refresh_from_db()
    removed.refresh_from_db()
    assert (repair.status, repair.result, repair.cost) == ("CLOSED", "REPAIRED", D("245.500"))
    assert (removed.state, removed.condition, removed.usage_since_repair) == (
        "IN_STOCK",
        "REPAIRED",
        0,
    )
    line = stock.line_for(motor, store)
    assert (line.qty_on_hand, line.qty_in_repair, line.average_cost) == (3, 0, before)
    movement = StockMovement.objects.get(movement_type="RETURN_FROM_REPAIR")
    assert movement.unit_cost == before


def test_send_from_stock_moves_out_at_cump(motor, store, manager):
    unit = SerialUnit.objects.get(serial_number="N-1")
    repairs.send(unit, user=manager, repair_type="INTERNAL", warehouse=store)
    movement = StockMovement.objects.get(movement_type="SENT_TO_REPAIR")
    assert (movement.quantity, movement.unit_cost) == (-1, cump(motor, store))
    line = stock.line_for(motor, store)
    assert (line.qty_on_hand, line.qty_in_repair) == (1, 1)
    assert serials.in_stock_count(motor, store) == 1


def test_external_repair_receipt_keeps_cump(removed, motor, store, manager, buyer, repairer):
    repair = repairs.send(
        removed,
        user=manager,
        repair_type="EXTERNAL",
        warehouse=store,
        repairer=repairer,
        unit_price=D("300"),
        expected_return_on=timezone.localdate() + timedelta(days=10),
    )
    line = repair.purchase_order_line
    order = line.purchase_order
    assert (order.status, order.supplier, line.quantity_ordered, line.item) == (
        "DRAFT",
        repairer,
        1,
        motor,
    )
    assert stock.line_for(motor, store).qty_on_order == 0
    with pytest.raises(BusinessRuleError):  # BC brouillon : à envoyer d'abord
        repairs.close(repair, user=manager, result="REPAIRED")
    orders.send(order, user=buyer, notify_supplier=False)
    assert stock.line_for(motor, store).qty_on_order == 0
    before = cump(motor, store)
    receipt = receipts.receive(
        order,
        user=manager,
        lines=[{"line": line, "quantity_received": D(1), "quantity_accepted": D(1)}],
    )
    repair.refresh_from_db()
    removed.refresh_from_db()
    assert (repair.status, repair.result, repair.cost) == ("CLOSED", "REPAIRED", D("300.000"))
    assert removed.state == "IN_STOCK"
    assert cump(motor, store) == before
    receipt_line = ReceiptLine.objects.get(receipt=receipt)
    assert receipt_line.stock_movement.movement_type == "RETURN_FROM_REPAIR"


def test_external_refusal_opens_nc_unit_stays_in_repair(
    removed, motor, store, manager, buyer, repairer
):
    repair = repairs.send(
        removed,
        user=manager,
        repair_type="EXTERNAL",
        warehouse=store,
        repairer=repairer,
        unit_price=D("150"),
    )
    order = orders.send(
        repair.purchase_order_line.purchase_order, user=buyer, notify_supplier=False
    )
    receipts.receive(
        order,
        user=manager,
        lines=[
            {
                "line": repair.purchase_order_line,
                "quantity_received": D(1),
                "quantity_accepted": D(0),
                "nc_type": "QUALITY",
                "nc_description": "Toujours en court-circuit",
            }
        ],
    )
    repair.refresh_from_db()
    removed.refresh_from_db()
    assert (repair.status, removed.state) == ("IN_REPAIR", "IN_REPAIR")
    assert order.nonconformities.count() == 1


def test_external_via_close_receives_the_line(removed, motor, store, manager, buyer, repairer):
    repair = repairs.send(
        removed,
        user=manager,
        repair_type="EXTERNAL",
        warehouse=store,
        repairer=repairer,
        unit_price=D("120"),
    )
    orders.send(repair.purchase_order_line.purchase_order, user=buyer, notify_supplier=False)
    repairs.close(repair, user=manager, result="REPAIRED")
    repair.refresh_from_db()
    assert (repair.status, repair.cost) == ("CLOSED", D("120.000"))
    assert repair.purchase_order_line.quantity_received == 1


def test_unrepaired_goes_back_to_removed_and_scrapped_to_scrap(removed, motor, store, manager):
    repair = repairs.send(removed, user=manager, repair_type="INTERNAL", warehouse=store)
    WorkOrder.objects.filter(pk=repair.work_order_id).update(base_state=BaseState.CLOSED)
    repairs.close(repair, user=manager, result="UNREPAIRED", cost=D("80"))
    removed.refresh_from_db()
    assert removed.state == "REMOVED"
    again = repairs.send(removed, user=manager, repair_type="INTERNAL", warehouse=store)
    WorkOrder.objects.filter(pk=again.work_order_id).update(base_state=BaseState.CLOSED)
    repairs.close(again, user=manager, result="SCRAPPED", diagnosis="Carcasse fendue")
    removed.refresh_from_db()
    assert removed.state == "SCRAPPED"
    assert stock.line_for(motor, store).qty_in_repair == 0


def test_cancel_returns_the_unit_where_it_was(motor, store, manager):
    unit = SerialUnit.objects.get(serial_number="N-1")
    repair = repairs.send(unit, user=manager, repair_type="INTERNAL", warehouse=store)
    repairs.cancel(repair, user=manager)
    unit.refresh_from_db()
    repair.refresh_from_db()
    assert (unit.state, repair.status) == ("IN_STOCK", RepairStatus.CANCELLED)
    assert repair.work_order.base_state == BaseState.CANCELLED
    line = stock.line_for(motor, store)
    assert (line.qty_on_hand, line.qty_in_repair) == (2, 0)


def test_cancel_refused_once_the_work_order_started(removed, store, manager):
    repair = repairs.send(removed, user=manager, repair_type="INTERNAL", warehouse=store)
    WorkOrder.objects.filter(pk=repair.work_order_id).update(base_state=BaseState.IN_PROGRESS)
    with pytest.raises(BusinessRuleError):
        repairs.cancel(repair, user=manager)


def test_only_removed_or_stocked_units_go_to_repair(removed, store, manager):
    repairs.send(removed, user=manager, repair_type="INTERNAL", warehouse=store)
    with pytest.raises(ValidationError):
        repairs.send(removed, user=manager, repair_type="INTERNAL", warehouse=store)
    assert ComponentRepair.objects.count() == 1


def test_rule_09_counts_units_in_repair(
    motor, store, manager, admin, local, django_capture_on_commit_callbacks
):
    line = stock.line_for(motor, store)
    policy, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
    replenishment.force(
        policy,
        user=admin,
        safety_stock=D(0),
        reorder_point=D(2),
        max_qty=D(3),
        order_qty_rule="UP_TO_MAX",
    )
    from apps.inventory.models import Item

    Item.objects.filter(pk=motor.pk).update(supply_policy="REORDER_POINT")
    unit = SerialUnit.objects.get(serial_number="N-1")
    with django_capture_on_commit_callbacks(execute=True):
        repairs.send(unit, user=manager, repair_type="INTERNAL", warehouse=store)
    # Disponible 1 + en réparation 1 = 2 : pas sous le point de commande.
    assert not PurchaseRequest.objects.filter(origin="REORDER").exists()
    auto_requests.check(stock.line_for(motor, store))
    assert not PurchaseRequest.objects.filter(origin="REORDER").exists()


def test_external_return_to_another_warehouse_refreshes_both(
    removed, motor, store, manager, buyer, repairer, site
):
    from apps.inventory.models import Warehouse
    from apps.inventory.services import warehouses

    annex = warehouses.save_warehouse(Warehouse(site=site, code="MAG-2", name="Annexe"), user=None)
    repair = repairs.send(
        removed,
        user=manager,
        repair_type="EXTERNAL",
        warehouse=store,
        repairer=repairer,
        unit_price=D("100"),
    )
    orders.send(repair.purchase_order_line.purchase_order, user=buyer, notify_supplier=False)
    assert stock.line_for(motor, store).qty_in_repair == 1
    repairs.close(repair, user=manager, result="REPAIRED", warehouse=annex)
    assert stock.line_for(motor, store).qty_in_repair == 0
    assert stock.line_for(motor, annex).qty_on_hand == 1
