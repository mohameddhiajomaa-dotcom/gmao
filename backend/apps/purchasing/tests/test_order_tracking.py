"""Suivi de tous les fournisseurs et retards visibles sur les OT (lot 10.1, tâche 6)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.models import Warehouse
from apps.inventory.services import warehouses
from apps.purchasing.models import PurchaseOrderLine, PurchaseRequest
from apps.purchasing.services import orders, receipts, tracking
from apps.purchasing.services import requests as pr_services
from apps.work.models import WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal
URL = "/api/v1/order-tracking/"


def today():
    return timezone.localdate()


@pytest.fixture
def make_sent(make_approved, site, bearing, buyer, store, condition):
    def make(supplier, *, quantity="10", where=None, promised=None, requested=None):
        request = make_approved(where or site, bearing, quantity)
        order = orders.from_request_lines(list(request.lines.all()), supplier=supplier, user=buyer)
        line = order.lines.get()
        if supplier.currency != "TND":
            line.unit_price = D("10")
            orders.save_line(line, user=buyer)
            order.exchange_rate = D("3.385")
            order.save(update_fields=["exchange_rate"])
        order = orders.send(order, user=buyer, notify_supplier=False)
        line = order.lines.get()
        if promised is not None:
            tracking.confirm(
                order, user=buyer, supplier_order_ref="AR", lines=[(line, today() + timedelta(1))]
            )
            PurchaseOrderLine.objects.filter(pk=line.pk).update(
                promised_on=promised,
                initial_promised_on=promised,
                expected_on=promised,
                requested_on=requested,
            )
        return order

    return make


def codes(response):
    return [row["order_code"] for row in response.json()["results"]]


def test_late_and_at_risk_lines_come_first(api_client, buyer, local, make_sent):
    normal = make_sent(local, promised=today() + timedelta(10))
    late = make_sent(local, promised=today() - timedelta(5))
    risky = make_sent(local, promised=today() + timedelta(8), requested=today() + timedelta(3))
    api_client.force_authenticate(buyer)
    response = api_client.get(URL)
    assert response.status_code == 200
    assert codes(response) == [risky.code, late.code, normal.code]
    rows = {row["order_code"]: row for row in response.json()["results"]}
    assert (rows[late.code]["late_days"], rows[risky.code]["is_at_risk"]) == (5, True)


def test_filters_late_and_supplier(api_client, buyer, local, importer, make_sent):
    make_sent(local, promised=today() + timedelta(10))
    late = make_sent(local, promised=today() - timedelta(2))
    foreign = make_sent(importer)
    api_client.force_authenticate(buyer)
    assert codes(api_client.get(URL, {"late": "true"})) == [late.code]
    assert codes(api_client.get(URL, {"supplier": str(importer.pk)})) == [foreign.code]


def test_received_and_cancelled_lines_are_hidden(
    api_client, buyer, storekeeper, local, make_sent, order
):
    received = make_sent(local)
    line = received.lines.get()
    receipts.receive(
        received,
        user=storekeeper,
        lines=[{"line": line, "quantity_received": D(10), "quantity_accepted": D(10)}],
    )
    orders.cancel(order, user=buyer, reason="Erreur")
    api_client.force_authenticate(buyer)
    assert api_client.get(URL).json()["count"] == 0


def test_other_sites_are_hidden(api_client, storekeeper, local, make_sent, other_site):
    warehouses.save_warehouse(
        Warehouse(site=other_site, code="MAG-SOU", name="Magasin Sousse", is_default=True),
        user=None,
    )
    here = make_sent(local)
    make_sent(local, where=other_site)
    api_client.force_authenticate(storekeeper)
    assert codes(api_client.get(URL)) == [here.code]


def test_expected_before_lists_what_the_storekeeper_awaits(
    api_client, storekeeper, local, make_sent
):
    soon = make_sent(local, promised=today() + timedelta(3))
    late = make_sent(local, promised=today() - timedelta(1))
    make_sent(local, promised=today() + timedelta(20))
    api_client.force_authenticate(storekeeper)
    response = api_client.get(URL, {"expected_before": str(today() + timedelta(7))})
    assert codes(response) == [late.code, soon.code]


def test_storekeeper_reads_tracking_with_cost_in_dinars(
    api_client, storekeeper, importer, make_sent
):
    make_sent(importer)
    api_client.force_authenticate(storekeeper)
    [row] = api_client.get(URL).json()["results"]
    assert (row["unit_price"], row["currency"], row["unit_cost_tnd"]) == (
        "10.0000",
        "EUR",
        "33.8500",
    )
    assert row["warehouse_code"] == "MAG-SFX"


@pytest.fixture
def awaited_part(work_order, make_item, admin, leader, local, buyer):
    """Pièce hors stock d'un OT, commandée et promise il y a 5 jours."""
    belt = make_item("Courroie XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    part = resources.save_part(
        WorkOrderPart(work_order=work_order, item=belt, quantity_planned=D(2)), user=admin
    )
    request = pr_services.from_work_order_part(part, user=leader)
    PurchaseRequest.objects.filter(pk=request.pk).update(status="APPROVED")
    order = orders.from_request_lines(list(request.lines.all()), supplier=local, user=buyer)
    order = orders.send(order, user=buyer, notify_supplier=False)
    line = order.lines.get()
    tracking.confirm(order, user=buyer, supplier_order_ref="AR", lines=[(line, today())])
    past = today() - timedelta(5)
    PurchaseOrderLine.objects.filter(pk=line.pk).update(
        promised_on=past, initial_promised_on=past, expected_on=past
    )
    return part, order


def test_a_work_order_part_shows_its_order_delay(api_client, manager, awaited_part):
    part, order = awaited_part
    api_client.force_authenticate(manager)
    rows = api_client.get(f"/api/v1/work-orders/{part.work_order_id}/parts/").json()
    [row] = [row for row in rows if row["id"] == str(part.pk)]
    supply = row["supply"]
    assert (supply["order_code"], supply["late_days"], supply["tracking_status"]) == (
        order.code,
        5,
        "CONFIRMED",
    )


def test_team_leader_sees_supply_on_the_work_order(api_client, leader, awaited_part):
    part, order = awaited_part
    api_client.force_authenticate(leader)
    rows = api_client.get(f"/api/v1/work-orders/{part.work_order_id}/parts/").json()
    [row] = [row for row in rows if row["id"] == str(part.pk)]
    assert row["supply"]["order_code"] == order.code
