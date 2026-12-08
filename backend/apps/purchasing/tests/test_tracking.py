"""Suivi des commandes (lot 10.1, tâche 1) : accusé de réception, reports, journal."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.people.models import Employee
from apps.purchasing import selectors
from apps.purchasing.models import OrderFollowUp, PurchaseRequest
from apps.purchasing.services import orders, tracking
from apps.purchasing.services import requests as pr_services
from apps.work.models import WorkOrder, WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal


def today():
    return timezone.localdate()


@pytest.fixture
def two_lines(make_approved, site, bearing, make_item, local, buyer, condition, store):
    seal = make_item("Joint torique 40x3", "4.000")
    first = make_approved(site, bearing, "10")
    second = make_approved(site, seal, "6", "4")
    order = orders.from_request_lines(
        [*first.lines.all(), *second.lines.all()], supplier=local, user=buyer
    )
    return orders.send(order, user=buyer, notify_supplier=False)


def test_sending_logs_the_order_and_awaits_confirmation(sent_order):
    assert sent_order.follow_ups.filter(event_type="SENT").count() == 1
    assert {line.tracking_status for line in sent_order.lines.all()} == {"AWAITING_CONFIRMATION"}


def test_confirming_keeps_the_first_promise(sent_order, buyer):
    line = sent_order.lines.get()
    promise = today() + timedelta(days=10)
    order = tracking.confirm(
        sent_order, user=buyer, supplier_order_ref="AR-55821", lines=[(line, promise)]
    )
    line.refresh_from_db()
    assert (order.status, order.supplier_order_ref) == ("CONFIRMED", "AR-55821")
    assert order.confirmed_at is not None
    assert (line.initial_promised_on, line.promised_on, line.expected_on) == (promise,) * 3
    assert line.tracking_status == "CONFIRMED"
    assert order.follow_ups.filter(event_type="CONFIRMED").exists()


def test_a_partial_confirmation_leaves_the_order_sent(two_lines, buyer):
    first, second = two_lines.lines.order_by("created_at")
    order = tracking.confirm(
        two_lines, user=buyer, supplier_order_ref="AR-1", lines=[(first, today())]
    )
    second.refresh_from_db()
    assert order.status == "SENT"
    assert second.tracking_status == "AWAITING_CONFIRMATION"


def test_a_promise_before_sending_is_refused(sent_order, buyer):
    line = sent_order.lines.get()
    with pytest.raises(ValidationError) as error:
        tracking.confirm(
            sent_order,
            user=buyer,
            supplier_order_ref="AR-1",
            lines=[(line, today() - timedelta(days=1))],
        )
    assert "promised_on" in error.value.message_dict


def test_confirming_a_draft_or_cancelled_order_is_refused(order, buyer):
    line = order.lines.get()
    with pytest.raises(BusinessRuleError):
        tracking.confirm(order, user=buyer, supplier_order_ref="AR-1", lines=[(line, today())])
    orders.cancel(order, user=buyer, reason="Erreur")
    with pytest.raises(BusinessRuleError):
        tracking.confirm(order, user=buyer, supplier_order_ref="AR-1", lines=[(line, today())])


@pytest.fixture
def promised(sent_order, buyer):
    line = sent_order.lines.get()
    tracking.confirm(
        sent_order, user=buyer, supplier_order_ref="AR-9", lines=[(line, today() + timedelta(5))]
    )
    line.refresh_from_db()
    return line


def test_rule_22_reschedule_needs_a_reason(promised, buyer):
    with pytest.raises(ValidationError) as error:
        tracking.reschedule(promised, user=buyer, new_date=today() + timedelta(9), reason=" ")
    assert "reason" in error.value.message_dict


def test_rule_22_reschedule_keeps_the_initial_promise(promised, buyer):
    first = promised.promised_on
    promised.reminder_count = 2
    promised.save(update_fields=["reminder_count"])
    later = today() + timedelta(days=12)
    line = tracking.reschedule(promised, user=buyer, new_date=later, reason="Rupture usine")
    line.refresh_from_db()
    assert (line.initial_promised_on, line.promised_on) == (first, later)
    assert (line.reschedule_count, line.reminder_count) == (1, 0)
    event = OrderFollowUp.objects.get(event_type="DATE_CHANGED")
    assert (event.old_date, event.new_date, event.comment, event.line) == (
        first,
        later,
        "Rupture usine",
        line,
    )


def test_rule_22_reschedule_notifies_buyer_and_work_order_lead(
    work_order, make_item, admin, leader, local, buyer, site, make_member, org
):
    lead_user = make_member("technician", site)
    lead = Employee.objects.create(
        organisation=org,
        site=site,
        employee_number="M0042",
        first_name="Karim",
        last_name="Trabelsi",
        user=lead_user,
    )
    WorkOrder.objects.filter(pk=work_order.pk).update(lead_employee=lead)
    belt = make_item("Courroie XPZ 1250", "45.000", stock_policy="NON_STOCKED")
    part = resources.save_part(
        WorkOrderPart(work_order=work_order, item=belt, quantity_planned=D(2)), user=admin
    )
    request = pr_services.from_work_order_part(part, user=leader)
    PurchaseRequest.objects.filter(pk=request.pk).update(status="APPROVED")
    order = orders.from_request_lines(list(request.lines.all()), supplier=local, user=buyer)
    order = orders.send(order, user=buyer, notify_supplier=False)
    line = order.lines.get()
    tracking.confirm(order, user=buyer, supplier_order_ref="AR-2", lines=[(line, today())])
    line.refresh_from_db()
    tracking.reschedule(line, user=buyer, new_date=today() + timedelta(7), reason="Transport")
    notified = set(
        Notification.objects.filter(event_type="PO_LATE").values_list("recipient", flat=True)
    )
    assert notified == {buyer.pk, lead_user.pk}


def test_reconfirming_a_promised_line_is_refused(promised, buyer):
    with pytest.raises(BusinessRuleError) as error:
        tracking.confirm(
            promised.purchase_order,
            user=buyer,
            supplier_order_ref="AR-9",
            lines=[(promised, today() + timedelta(8))],
        )
    assert error.value.code == "already_promised"


def test_late_days_and_risk(promised):
    promised.requested_on = today() + timedelta(days=2)
    promised.save(update_fields=["requested_on"])
    [line] = selectors.tracked_lines(
        promised.purchase_order.lines.all(), today=promised.promised_on + timedelta(days=3)
    )
    assert (line.late_days, line.needed_on, line.is_at_risk) == (
        3,
        today() + timedelta(days=2),
        True,
    )
    [line] = selectors.tracked_lines(promised.purchase_order.lines.all(), today=today())
    assert line.late_days == 0


def test_storekeeper_reads_but_does_not_confirm(api_client, storekeeper, sent_order):
    api_client.force_authenticate(storekeeper)
    url = f"/api/v1/purchase-orders/{sent_order.pk}/"
    response = api_client.get(url)
    assert response.status_code == 200
    assert response.json()["lines"][0]["tracking_status"] == "AWAITING_CONFIRMATION"
    line = sent_order.lines.get()
    response = api_client.post(
        url + "confirm/",
        {
            "supplier_order_ref": "AR-1",
            "lines": [{"id": str(line.pk), "promised_on": str(today())}],
        },
        format="json",
    )
    assert response.status_code == 403


def test_buyer_confirms_and_reschedules_through_the_api(api_client, buyer, sent_order):
    api_client.force_authenticate(buyer)
    line = sent_order.lines.get()
    url = f"/api/v1/purchase-orders/{sent_order.pk}/"
    response = api_client.post(
        url + "confirm/",
        {
            "supplier_order_ref": "AR-7",
            "lines": [{"id": str(line.pk), "promised_on": str(today())}],
        },
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["status"] == "CONFIRMED"
    response = api_client.post(
        f"{url}lines/{line.pk}/reschedule/",
        {"new_promised_on": str(today() + timedelta(4)), "reason": "Retard transporteur"},
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["reschedule_count"] == 1
    events = [row["event_type"] for row in api_client.get(url + "follow-ups/").json()]
    assert events[:3] == ["DATE_CHANGED", "CONFIRMED", "SENT"]


def test_buyer_adds_a_phone_note(api_client, buyer, sent_order):
    api_client.force_authenticate(buyer)
    response = api_client.post(
        f"/api/v1/purchase-orders/{sent_order.pk}/follow-ups/",
        {"event_type": "NOTE", "channel": "PHONE", "comment": "Appel : expédition vendredi"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["channel"], body["is_automatic"], body["author_name"]) == (
        "PHONE",
        False,
        buyer.full_name,
    )


def test_only_notes_and_manual_reminders_can_be_added(api_client, buyer, storekeeper, sent_order):
    api_client.force_authenticate(buyer)
    url = f"/api/v1/purchase-orders/{sent_order.pk}/follow-ups/"
    response = api_client.post(url, {"event_type": "CONFIRMED", "comment": "x"}, format="json")
    assert response.status_code == 400
    api_client.force_authenticate(storekeeper)
    assert api_client.get(url).status_code == 200
    response = api_client.post(url, {"event_type": "NOTE", "comment": "x"}, format="json")
    assert response.status_code == 403
