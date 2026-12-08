"""Réceptions et entrée en stock (lot 10.1, tâche 4)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.inventory.models import StockMovement, Warehouse
from apps.inventory.services import stock, warehouses
from apps.people.models import Employee
from apps.purchasing.models import PurchaseRequest, Receipt
from apps.purchasing.services import orders, receipts, shipments
from apps.purchasing.services import requests as pr_services
from apps.work.models import WorkOrder, WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal


def row(line, received, accepted=None, **extra):
    accepted = received if accepted is None else accepted
    return {
        "line": line,
        "quantity_received": D(received),
        "quantity_accepted": D(accepted),
        **extra,
    }


def on_order(item, warehouse) -> Decimal:
    return stock.line_for(item, warehouse).qty_on_order


@pytest.fixture
def euro_order(make_approved, site, bearing, importer, buyer, store):
    """BC en EUR : 4 roulements à 10,0000 EUR, taux 3,385, envoyé."""

    def make(quantity="4", send=True):
        request = make_approved(site, bearing, quantity)
        order = orders.from_request_lines(list(request.lines.all()), supplier=importer, user=buyer)
        line = order.lines.get()
        line.unit_price = D("10")
        orders.save_line(line, user=buyer)
        if not send:
            return order
        order.exchange_rate = D("3.385")
        order.save(update_fields=["exchange_rate"])
        return orders.send(order, user=buyer, notify_supplier=False)

    return make


def test_a_full_receipt_enters_stock_and_closes_the_lines(sent_order, storekeeper, bearing, store):
    line = sent_order.lines.get()
    receipt = receipts.receive(
        sent_order, user=storekeeper, lines=[row(line, 10)], delivery_note_ref="BL-778"
    )
    assert receipt.code.startswith("REC-")
    [receipt_line] = receipt.lines.all()
    assert receipt_line.stock_movement.quantity == D(10)
    assert stock.line_for(bearing, store).qty_on_hand == D(10)
    sent_order.refresh_from_db()
    line.refresh_from_db()
    assert (sent_order.status, line.tracking_status, line.quantity_received) == (
        "RECEIVED",
        "RECEIVED",
        D(10),
    )
    assert on_order(bearing, store) == 0
    assert sent_order.follow_ups.filter(event_type="DELIVERED").exists()


def test_a_partial_receipt(sent_order, storekeeper, bearing, store):
    line = sent_order.lines.get()
    receipts.receive(sent_order, user=storekeeper, lines=[row(line, 6)])
    sent_order.refresh_from_db()
    line.refresh_from_db()
    assert (sent_order.status, line.tracking_status, line.remaining) == (
        "PARTIALLY_RECEIVED",
        "PARTIALLY_RECEIVED",
        D(4),
    )
    assert on_order(bearing, store) == D(4)


def test_cump_uses_the_converted_price(euro_order, storekeeper, bearing, store):
    stock.receive(bearing, store, D(10), D(30), user=None)
    order = euro_order("10")
    receipt = receipts.receive(order, user=storekeeper, lines=[row(order.lines.get(), 10)])
    movement = receipt.lines.get().stock_movement
    assert movement.unit_cost == D("33.8500")
    assert stock.line_for(bearing, store).average_cost == D("31.9250")


def test_only_the_accepted_quantity_enters_stock(sent_order, storekeeper, bearing, store):
    line = sent_order.lines.get()
    receipt = receipts.receive(
        sent_order,
        user=storekeeper,
        lines=[row(line, 10, 8, nc_type="QUALITY", nc_description="Cages rouillées")],
    )
    assert receipt.lines.get().quantity_rejected == D(2)
    assert stock.line_for(bearing, store).qty_on_hand == D(8)
    line.refresh_from_db()
    assert (line.quantity_received, line.remaining) == (D(8), D(2))


def test_a_refusal_needs_a_reason(sent_order, storekeeper):
    with pytest.raises(ValidationError) as error:
        receipts.receive(sent_order, user=storekeeper, lines=[row(sent_order.lines.get(), 10, 8)])
    assert "lines.0.nc_type" in error.value.message_dict


def test_accepting_more_than_the_remaining_is_refused(sent_order, storekeeper):
    with pytest.raises(ValidationError) as error:
        receipts.receive(sent_order, user=storekeeper, lines=[row(sent_order.lines.get(), 11)])
    assert "lines.0.quantity_accepted" in error.value.message_dict


def test_two_receipts_never_exceed_the_order(sent_order, storekeeper):
    line = sent_order.lines.get()
    receipts.receive(sent_order, user=storekeeper, lines=[row(line, 6)])
    line.refresh_from_db()
    with pytest.raises(ValidationError):
        receipts.receive(sent_order, user=storekeeper, lines=[row(line, 5)])
    receipts.receive(sent_order, user=storekeeper, lines=[row(line, 4)])
    line.refresh_from_db()
    assert line.quantity_received == D(10)


def test_receipt_is_all_or_nothing(
    make_approved, site, bearing, make_item, local, buyer, condition, store, storekeeper
):
    grease = make_item("Graisse lithium EP2", "12.000", tracking="LOT")
    first = make_approved(site, bearing, "10")
    second = make_approved(site, grease, "5", "12")
    order = orders.from_request_lines(
        [*first.lines.all(), *second.lines.all()], supplier=local, user=buyer
    )
    order = orders.send(order, user=buyer, notify_supplier=False)
    line_a, line_b = order.lines.order_by("created_at")
    with pytest.raises(ValidationError) as error:
        receipts.receive(order, user=storekeeper, lines=[row(line_a, 10), row(line_b, 5)])
    assert "lines.1.lot_number" in error.value.message_dict
    assert not StockMovement.objects.exists()
    assert not Receipt.objects.exists()
    line_a.refresh_from_db()
    assert line_a.quantity_received == 0


def test_a_line_for_a_work_order_costs_the_part(
    work_order, make_item, admin, leader, local, buyer, site, make_member, org, storekeeper
):
    lead_user = make_member("technician", site)
    lead = Employee.objects.create(
        organisation=org, site=site, employee_number="M0042", first_name="Karim",
        last_name="Trabelsi", user=lead_user,
    )  # fmt: skip
    WorkOrder.objects.filter(pk=work_order.pk).update(lead_employee=lead)
    belt = make_item("Courroie XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    part = resources.save_part(
        WorkOrderPart(work_order=work_order, item=belt, quantity_planned=D(2)), user=admin
    )
    request = pr_services.from_work_order_part(part, user=leader)
    PurchaseRequest.objects.filter(pk=request.pk).update(status="APPROVED")
    order = orders.from_request_lines(list(request.lines.all()), supplier=local, user=buyer)
    line = order.lines.get()
    line.unit_price = D("47.5")
    orders.save_line(line, user=buyer)
    order = orders.send(order, user=buyer, notify_supplier=False)
    receipt = receipts.receive(order, user=storekeeper, lines=[row(order.lines.get(), 2)])
    assert receipt.lines.get().stock_movement is None
    assert not StockMovement.objects.exists()
    part.refresh_from_db()
    assert part.unit_cost == D("47.500")
    assert list(
        Notification.objects.filter(event_type="PART_RECEIVED").values_list("recipient", flat=True)
    ) == [lead_user.pk]


def test_receipt_from_a_shipment_delivers_it(sent_order, buyer, storekeeper):
    line = sent_order.lines.get()
    shipment = shipments.announce(sent_order, user=buyer, lines=[(line, D(10))])
    receipts.receive(sent_order, user=storekeeper, lines=[row(line, 10)], shipment=shipment)
    shipment.refresh_from_db()
    assert (shipment.status, shipment.arrived_on) == ("DELIVERED", timezone.localdate())


def test_cancelling_a_received_order_is_refused(sent_order, storekeeper, buyer):
    receipts.receive(sent_order, user=storekeeper, lines=[row(sent_order.lines.get(), 3)])
    with pytest.raises(BusinessRuleError) as error:
        orders.cancel(sent_order, user=buyer, reason="Trop tard")
    assert error.value.code == "received"


def test_closing_a_partially_received_order_frees_on_order(
    sent_order, storekeeper, buyer, bearing, store
):
    line = sent_order.lines.get()
    receipts.receive(sent_order, user=storekeeper, lines=[row(line, 6)])
    orders.close(sent_order, user=buyer)
    line.refresh_from_db()
    assert on_order(bearing, store) == 0
    assert line.tracking_status == "PARTIALLY_RECEIVED"


def test_receipt_on_a_draft_order_is_refused(order, storekeeper):
    with pytest.raises(BusinessRuleError):
        receipts.receive(order, user=storekeeper, lines=[row(order.lines.get(), 1)])


def receipt_payload(line, received="10", accepted="10"):
    return {
        "delivery_note_ref": "BL-778",
        "lines": [
            {"line": str(line.pk), "quantity_received": received, "quantity_accepted": accepted}
        ],
    }


def test_storekeeper_receives(api_client, storekeeper, sent_order):
    api_client.force_authenticate(storekeeper)
    url = f"/api/v1/purchase-orders/{sent_order.pk}/receipts/"
    response = api_client.post(url, receipt_payload(sent_order.lines.get()), format="json")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert body["code"].startswith("REC-")
    assert body["lines"][0]["unit_cost"] == "18.5000"
    assert api_client.get(url).json()[0]["delivery_note_ref"] == "BL-778"


def test_a_technician_cannot_receive(api_client, make_member, site, sent_order):
    api_client.force_authenticate(make_member("technician", site))
    response = api_client.post(
        f"/api/v1/purchase-orders/{sent_order.pk}/receipts/",
        receipt_payload(sent_order.lines.get()),
        format="json",
    )
    assert response.status_code in (403, 404)


def test_api_errors_point_at_the_line(api_client, storekeeper, sent_order):
    api_client.force_authenticate(storekeeper)
    response = api_client.post(
        f"/api/v1/purchase-orders/{sent_order.pk}/receipts/",
        receipt_payload(sent_order.lines.get(), "10", "12"),
        format="json",
    )
    assert response.status_code == 400
    assert "lines.0.quantity_accepted" in response.json()["errors"]


def test_order_lines_show_cost_in_dinars(api_client, buyer, euro_order):
    api_client.force_authenticate(buyer)
    order = euro_order("4")
    body = api_client.get(f"/api/v1/purchase-orders/{order.pk}/").json()
    assert body["lines"][0]["unit_cost_tnd"] == "33.8500"
    assert body["lines"][0]["amount_tnd"] == "135.400"
    assert body["total_excl_tax_tnd"] == "135.400"
    draft = euro_order("4", send=False)
    body = api_client.get(f"/api/v1/purchase-orders/{draft.pk}/").json()
    assert body["lines"][0]["unit_cost_tnd"] is None
    assert body["total_excl_tax_tnd"] is None


def test_receipts_list_shows_value_in_dinars(
    api_client,
    euro_order,
    storekeeper,
    buyer,
    make_approved,
    other_site,
    bearing,
    local,
    condition,
    make_member,
):
    order = euro_order("10")
    receipts.receive(
        order,
        user=storekeeper,
        lines=[row(order.lines.get(), 10, 8, nc_type="DAMAGED", nc_description="Cartons")],
    )
    warehouses.save_warehouse(
        Warehouse(site=other_site, code="MAG-SOU", name="Magasin Sousse", is_default=True),
        user=None,
    )
    there = make_approved(other_site, bearing, "3")
    far = orders.from_request_lines(list(there.lines.all()), supplier=local, user=buyer)
    far = orders.send(far, user=buyer, notify_supplier=False)
    receipts.receive(far, user=buyer, lines=[row(far.lines.get(), 3)])

    api_client.force_authenticate(storekeeper)  # magasinier du seul site SFX
    rows = api_client.get("/api/v1/receipts/").json()["results"]
    assert [r["order_code"] for r in rows] == [order.code]
    assert (rows[0]["value_tnd"], rows[0]["rejected_lines"]) == ("270.800", 1)
    detail = api_client.get(f"/api/v1/receipts/{rows[0]['id']}/").json()
    assert detail["lines"][0]["value_tnd"] == "270.800"

    api_client.force_authenticate(buyer)
    assert api_client.get("/api/v1/receipts/").json()["count"] == 2
    filtered = api_client.get(f"/api/v1/receipts/?supplier={local.pk}").json()
    assert [r["order_code"] for r in filtered["results"]] == [far.code]
    tomorrow = timezone.localdate() + timedelta(days=1)
    assert api_client.get(f"/api/v1/receipts/?from={tomorrow}").json()["count"] == 0


def test_order_lines_expose_lot_tracking(api_client, buyer, make_approved, site, make_item, local):
    grease = make_item("Graisse lithium EP2", "12.000", tracking="LOT", has_expiry=True)
    request = make_approved(site, grease, "5", "12")
    order = orders.from_request_lines(list(request.lines.all()), supplier=local, user=buyer)
    api_client.force_authenticate(buyer)
    [line] = api_client.get(f"/api/v1/purchase-orders/{order.pk}/").json()["lines"]
    assert (line["item_tracking"], line["item_has_expiry"]) == ("LOT", True)


def test_audit_70_a_receipt_cannot_predate_the_order(sent_order, storekeeper):
    from datetime import timedelta

    from django.core.exceptions import ValidationError as DjangoValidationError

    line = sent_order.lines.get()
    with pytest.raises(DjangoValidationError) as error:
        receipts.receive(
            sent_order,
            user=storekeeper,
            lines=[row(line, 10)],
            received_at=sent_order.sent_at - timedelta(days=2),
        )
    assert "received_at" in error.value.message_dict


def test_audit_96_an_order_in_dinars_has_a_rate_of_one(order, buyer):
    from django.core.exceptions import ValidationError as DjangoValidationError

    from apps.purchasing.services import orders as order_services

    with pytest.raises(DjangoValidationError) as error:
        order_services.update_order(order, user=buyer, exchange_rate=D("3.2"))
    assert "exchange_rate" in error.value.message_dict
