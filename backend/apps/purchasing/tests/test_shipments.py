"""Expéditions annoncées par le fournisseur (lot 10.1, tâche 3)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.purchasing.models import OrderFollowUp
from apps.purchasing.services import orders, shipments, tracking

pytestmark = pytest.mark.django_db
D = Decimal


def today():
    return timezone.localdate()


@pytest.fixture
def confirmed(sent_order, buyer):
    line = sent_order.lines.get()
    tracking.confirm(
        sent_order, user=buyer, supplier_order_ref="AR-1", lines=[(line, today() + timedelta(10))]
    )
    sent_order.refresh_from_db()
    return sent_order


def test_announcing_ships_the_lines(confirmed, buyer):
    line = confirmed.lines.get()
    eta = today() + timedelta(days=6)
    shipment = shipments.announce(
        confirmed,
        user=buyer,
        lines=[(line, D(10))],
        carrier_name="Aramex",
        tracking_number="AX123",
        eta=eta,
    )
    line.refresh_from_db()
    assert (shipment.status, shipment.customs_status) == ("ANNOUNCED", "NOT_REQUIRED")
    assert (line.tracking_status, line.expected_on) == ("SHIPPED", eta)
    assert OrderFollowUp.objects.filter(event_type="SHIPPED").count() == 1


def test_an_import_supplier_starts_customs_pending(
    make_approved, site, bearing, importer, buyer, store
):
    request = make_approved(site, bearing)
    order = orders.from_request_lines(list(request.lines.all()), supplier=importer, user=buyer)
    order.exchange_rate = D("3.385")
    order.save(update_fields=["exchange_rate"])
    order = orders.send(order, user=buyer, notify_supplier=False)
    shipment = shipments.announce(
        order, user=buyer, lines=[(order.lines.get(), D(4))], transport_mode="SEA"
    )
    assert shipment.customs_status == "PENDING"


def test_more_than_the_remaining_quantity_is_refused(confirmed, buyer):
    line = confirmed.lines.get()
    with pytest.raises(ValidationError):
        shipments.announce(confirmed, user=buyer, lines=[(line, D(11))])
    shipments.announce(confirmed, user=buyer, lines=[(line, D(6))])
    with pytest.raises(ValidationError):  # 6 déjà en route sur 10
        shipments.announce(confirmed, user=buyer, lines=[(line, D(5))])
    shipments.announce(confirmed, user=buyer, lines=[(line, D(4))])


def test_lines_at_customs(confirmed, buyer):
    line = confirmed.lines.get()
    shipment = shipments.announce(confirmed, user=buyer, lines=[(line, D(10))])
    shipments.update(shipment, user=buyer, status="AT_CUSTOMS", customs_status="PENDING")
    line.refresh_from_db()
    assert line.tracking_status == "AT_CUSTOMS"
    assert OrderFollowUp.objects.filter(event_type="CUSTOMS_UPDATE").count() == 1


def test_held_customs_notifies_the_buyer(confirmed, buyer):
    shipment = shipments.announce(confirmed, user=buyer, lines=[(confirmed.lines.get(), D(10))])
    shipments.update(shipment, user=buyer, customs_status="HELD")
    assert list(
        Notification.objects.filter(event_type="PO_LATE").values_list("recipient", flat=True)
    ) == [buyer.pk]


def test_cancelling_a_shipment_restores_the_promise(confirmed, buyer):
    line = confirmed.lines.get()
    shipment = shipments.announce(
        confirmed, user=buyer, lines=[(line, D(10))], eta=today() + timedelta(days=20)
    )
    shipments.cancel(shipment, user=buyer)
    line.refresh_from_db()
    assert (line.tracking_status, line.expected_on) == ("CONFIRMED", line.promised_on)


def test_announcing_resets_the_reminder_count(confirmed, buyer):
    line = confirmed.lines.get()
    line.reminder_count = 2
    line.save(update_fields=["reminder_count"])
    shipments.announce(confirmed, user=buyer, lines=[(line, D(10))])
    line.refresh_from_db()
    assert line.reminder_count == 0


def test_shipment_on_a_draft_order_is_refused(order, buyer):
    with pytest.raises(BusinessRuleError):
        shipments.announce(order, user=buyer, lines=[(order.lines.get(), D(1))])


def test_storekeeper_announces_a_shipment(api_client, storekeeper, confirmed):
    api_client.force_authenticate(storekeeper)
    line = confirmed.lines.get()
    url = f"/api/v1/purchase-orders/{confirmed.pk}/shipments/"
    response = api_client.post(
        url,
        {
            "transport_mode": "ROAD",
            "carrier_name": "Transport Ben Salah",
            "tracking_url": "https://suivi.example.tn/AX123",
            "eta": str(today() + timedelta(days=3)),
            "lines": [{"purchase_order_line": str(line.pk), "quantity": "10"}],
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    shipment_id = response.json()["id"]
    assert response.json()["lines"][0]["quantity"] == "10.000"
    response = api_client.patch(f"{url}{shipment_id}/", {"status": "IN_TRANSIT"}, format="json")
    assert response.status_code == 200, response.json()
    assert api_client.get(url).json()[0]["status"] == "IN_TRANSIT"


def test_a_maintenance_manager_cannot_announce(api_client, manager, confirmed):
    api_client.force_authenticate(manager)
    line = confirmed.lines.get()
    response = api_client.post(
        f"/api/v1/purchase-orders/{confirmed.pk}/shipments/",
        {"lines": [{"purchase_order_line": str(line.pk), "quantity": "1"}]},
        format="json",
    )
    assert response.status_code == 403
