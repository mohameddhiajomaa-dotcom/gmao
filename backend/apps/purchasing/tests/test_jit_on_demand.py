"""Juste-à-temps et approvisionnement à la demande (lot 11.3, tâche 4) : DA brouillon calées
sur les besoins des OT."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.services import classification, stock
from apps.purchasing.models import PurchaseRequest
from apps.purchasing.services import auto_requests
from apps.work.models import WorkOrder, WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def jit_item(bearing, condition, admin, store):
    classification.set_policy(bearing, user=admin, supply_policy="JUST_IN_TIME")
    condition.lead_time_days = 10
    condition.save()
    return bearing


def _approved(work_order, *, start_in_days=20, state="APPROVED"):
    start = timezone.now() + timedelta(days=start_in_days) if start_in_days is not None else None
    WorkOrder.objects.filter(pk=work_order.pk).update(base_state=state, planned_start=start)
    work_order.refresh_from_db()
    return work_order


def _part(work_order, item, quantity, admin, capture, store=None):
    with capture(execute=True):
        return resources.save_part(
            WorkOrderPart(
                work_order=work_order, item=item, quantity_planned=D(quantity), warehouse=store
            ),
            user=admin,
        )


def test_jit_orders_on_the_computed_day_not_before(
    jit_item, work_order, admin, storekeeper, django_capture_on_commit_callbacks
):
    order = _approved(work_order)
    part = _part(order, jit_item, 4, admin, django_capture_on_commit_callbacks)
    day = auto_requests.order_by_date(part, lead_days=10, margin_days=2)
    start = timezone.localtime(order.planned_start).date()
    # Début − 10 jours − 2 jours ouvrés.
    assert (start - timedelta(days=10) - day).days >= 2
    assert day.weekday() < 5
    assert auto_requests.just_in_time(day - timedelta(days=1)) == 0
    assert auto_requests.just_in_time(day) == 1


def test_jit_ignores_a_work_order_without_planned_start(
    jit_item, work_order, admin, storekeeper, django_capture_on_commit_callbacks
):
    order = _approved(work_order, start_in_days=None)
    part = _part(order, jit_item, 4, admin, django_capture_on_commit_callbacks)
    assert auto_requests.order_by_date(part, lead_days=10, margin_days=2) is None
    assert auto_requests.just_in_time(timezone.localdate() + timedelta(days=60)) == 0


def test_jit_ignores_a_covered_need(
    jit_item, work_order, admin, store, storekeeper, django_capture_on_commit_callbacks
):
    stock.receive(jit_item, store, D(10), D(18), user=None)
    order = _approved(work_order)
    _part(order, jit_item, 4, admin, django_capture_on_commit_callbacks)
    assert auto_requests.just_in_time(timezone.localdate() + timedelta(days=30)) == 0


def test_jit_never_twice_for_a_part(
    jit_item, work_order, admin, storekeeper, django_capture_on_commit_callbacks
):
    order = _approved(work_order)
    _part(order, jit_item, 4, admin, django_capture_on_commit_callbacks)
    later = timezone.localdate() + timedelta(days=30)
    assert auto_requests.just_in_time(later) == 1
    assert auto_requests.just_in_time(later) == 0
    assert PurchaseRequest.objects.count() == 1


def test_jit_request_wants_the_planned_start(
    jit_item, work_order, admin, store, local, storekeeper, django_capture_on_commit_callbacks
):
    stock.receive(jit_item, store, D(1), D(18), user=None)
    order = _approved(work_order)
    part = _part(order, jit_item, 4, admin, django_capture_on_commit_callbacks)
    auto_requests.just_in_time(timezone.localdate() + timedelta(days=30))
    request = PurchaseRequest.objects.get()
    assert (request.origin, request.status) == ("JUST_IN_TIME", "DRAFT")
    assert request.needed_by == timezone.localtime(order.planned_start).date()
    assert request.work_order == order and request.preferred_supplier == local
    row = request.lines.get()
    assert (row.work_order_part, row.quantity) == (part, D(3))  # 4 − 1 réservé


def test_on_demand_part_on_an_approved_order_creates_a_draft_request(
    make_item, work_order, admin, storekeeper, django_capture_on_commit_callbacks
):
    belt = make_item("Courroie XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    order = _approved(work_order, state="PLANNED")
    part = _part(order, belt, 2, admin, django_capture_on_commit_callbacks)
    request = PurchaseRequest.objects.get()
    assert (request.origin, request.status) == ("ON_DEMAND", "DRAFT")
    assert request.needed_by == timezone.localtime(order.planned_start).date()
    row = request.lines.get()
    assert (row.work_order_part, row.quantity, row.warehouse) == (part, D(2), None)


def test_on_demand_uses_the_stock_first(
    bearing, work_order, admin, store, storekeeper, django_capture_on_commit_callbacks
):
    classification.set_policy(bearing, user=admin, supply_policy="ON_DEMAND")
    stock.receive(bearing, store, D(3), D(18), user=None)
    order = _approved(work_order)
    _part(order, bearing, 5, admin, django_capture_on_commit_callbacks)
    row = PurchaseRequest.objects.get(origin="ON_DEMAND").lines.get()
    assert (row.quantity, row.warehouse) == (D(2), store)


def test_on_demand_never_twice_for_a_part(
    make_item, work_order, admin, storekeeper, django_capture_on_commit_callbacks
):
    belt = make_item("Courroie XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    order = _approved(work_order)
    part = _part(order, belt, 2, admin, django_capture_on_commit_callbacks)
    part.quantity_planned = D(3)
    with django_capture_on_commit_callbacks(execute=True):
        resources.save_part(part, user=admin)
    assert PurchaseRequest.objects.count() == 1


def test_on_demand_ignores_a_draft_work_order(
    make_item, work_order, admin, storekeeper, django_capture_on_commit_callbacks
):
    belt = make_item("Courroie XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    _part(work_order, belt, 2, admin, django_capture_on_commit_callbacks)
    assert not PurchaseRequest.objects.exists()


def test_replenishment_tab_lists_the_next_needs(
    api_client, jit_item, work_order, admin, store, storekeeper, django_capture_on_commit_callbacks
):
    order = _approved(work_order)
    _part(order, jit_item, 4, admin, django_capture_on_commit_callbacks)
    line = stock.line_for(jit_item, store)
    api_client.force_authenticate(storekeeper)
    data = api_client.get(f"/api/v1/stock/{line.pk}/replenishment/").data
    assert data["policy"] == "JUST_IN_TIME"
    [need] = data["needs"]
    assert need["work_order_code"] == order.code
    assert need["quantity_needed"] == "4.000"
    assert need["needed_by"] == timezone.localtime(order.planned_start).date().isoformat()
    assert need["order_by"] is not None and need["open_request"] is None
