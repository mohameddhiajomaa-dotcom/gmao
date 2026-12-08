from decimal import Decimal

import pytest

from apps.common.exceptions import BusinessRuleError
from apps.inventory.services import stock
from apps.purchasing.services import orders
from apps.purchasing.services import requests as pr_services
from apps.work.models import WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal


def on_order(item, warehouse) -> Decimal:
    return stock.line_for(item, warehouse).qty_on_order


@pytest.fixture
def approved(leader, manager, site, bearing, store):
    request = pr_services.create_request(
        user=leader,
        site=site,
        lines=[{"item": bearing, "quantity": D(10), "estimated_unit_price": D(20)}],
    )
    pr_services.submit(request, user=leader)
    return pr_services.approve(request, user=manager)


@pytest.fixture
def sent(approved, local, buyer):
    order = orders.from_request_lines(list(approved.lines.all()), supplier=local, user=buyer)
    line = order.lines.get()
    line.quantity_ordered = D(12)
    orders.save_line(line, user=buyer)
    return orders.send(order, user=buyer)


def test_an_approved_request_is_on_order(approved, bearing, store):
    assert on_order(bearing, store) == 10


def test_a_draft_order_keeps_the_request_on_order(approved, bearing, store, local, buyer):
    orders.from_request_lines(list(approved.lines.all()), supplier=local, user=buyer)
    assert on_order(bearing, store) == 10


def test_a_sent_order_counts_its_remainder_once(sent, bearing, store):
    assert on_order(bearing, store) == 12


def test_cancelling_the_order_returns_to_the_request(sent, bearing, store, buyer):
    orders.cancel(sent, user=buyer, reason="Délai trop long")
    assert on_order(bearing, store) == 10


def test_a_cancelled_request_is_no_longer_on_order(approved, bearing, store, leader):
    pr_services.cancel(approved, user=leader)
    assert on_order(bearing, store) == 0


def add_part(work_order, item, planned, user):
    return resources.save_part(
        WorkOrderPart(work_order=work_order, item=item, quantity_planned=D(planned)), user=user
    )


def test_a_request_from_a_non_stocked_part(work_order, make_item, admin, leader):
    belt = make_item("Courroie spéciale XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    part = add_part(work_order, belt, 2, admin)
    request = pr_services.from_work_order_part(part, user=leader)
    assert (request.origin, request.status, request.work_order) == (
        "WORK_ORDER",
        "DRAFT",
        work_order,
    )
    [line] = request.lines.all()
    assert (line.work_order_part, line.warehouse, line.quantity) == (part, None, D(2))
    assert line.estimated_unit_price == D("45.000")


def test_a_request_from_a_stocked_part_short_of_stock(work_order, bearing, store, admin, leader):
    stock.receive(bearing, store, D(3), D(20), user=None)
    part = add_part(work_order, bearing, 5, admin)
    request = pr_services.from_work_order_part(part, user=leader)
    [line] = request.lines.all()
    assert (line.quantity, line.warehouse) == (D(2), store)


def test_an_open_request_blocks_a_second_one(work_order, make_item, admin, leader):
    belt = make_item("Courroie spéciale XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    part = add_part(work_order, belt, 2, admin)
    pr_services.from_work_order_part(part, user=leader)
    with pytest.raises(BusinessRuleError) as error:
        pr_services.from_work_order_part(part, user=leader)
    assert error.value.code == "already_requested"


def test_a_covered_stocked_part_is_refused(work_order, bearing, store, admin, leader):
    stock.receive(bearing, store, D(10), D(20), user=None)
    part = add_part(work_order, bearing, 5, admin)
    with pytest.raises(BusinessRuleError) as error:
        pr_services.from_work_order_part(part, user=leader)
    assert error.value.code == "covered"


def test_requesting_from_the_work_order_api(
    api_client, work_order, make_item, admin, leader, make_member, site
):
    belt = make_item("Courroie spéciale XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    part = add_part(work_order, belt, 2, admin)
    url = f"/api/v1/work-orders/{work_order.pk}/parts/{part.pk}/request-purchase/"
    api_client.force_authenticate(make_member("technician", site))
    assert api_client.post(url, {}, format="json").status_code == 403
    api_client.force_authenticate(leader)
    response = api_client.post(url, {"quantity": "3"}, format="json")
    assert response.status_code == 201
    body = response.json()
    assert body["code"].startswith("DA-") and body["status"] == "DRAFT"
    parts = api_client.get(f"/api/v1/work-orders/{work_order.pk}/parts/").json()
    assert parts[0]["purchase_request"] == body


def test_a_free_text_part_keeps_its_unit_cost(work_order, admin, leader):
    part = resources.save_part(
        WorkOrderPart(
            work_order=work_order,
            description="Kit de joints spécial vérin Ø 80",
            quantity_planned=D(1),
            unit_cost=D("120.000"),
        ),
        user=admin,
    )
    request = pr_services.from_work_order_part(part, user=leader)
    [line] = request.lines.all()
    assert (line.description, line.estimated_unit_price) == (
        "Kit de joints spécial vérin Ø 80",
        D("120.000"),
    )
