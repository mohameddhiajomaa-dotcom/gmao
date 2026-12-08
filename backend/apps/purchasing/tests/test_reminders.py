"""Relances automatiques (lot 10.1, tâche 2 ; règle 22)."""

from datetime import date, datetime, time

import pytest
from django.utils import timezone

from apps.core.models import Notification
from apps.people.models import Employee
from apps.purchasing.models import OrderFollowUp, PurchaseOrder
from apps.purchasing.services import orders, reminders, tracking

pytestmark = pytest.mark.django_db

WED_4, THU_5, FRI_6, SAT_7 = (
    date(2026, 11, 4),
    date(2026, 11, 5),
    date(2026, 11, 6),
    date(2026, 11, 7),
)
MON_9, WED_11, FRI_13 = date(2026, 11, 9), date(2026, 11, 11), date(2026, 11, 13)
MON_16, TUE_17, WED_18, THU_19, FRI_20 = (date(2026, 11, day) for day in (16, 17, 18, 19, 20))
MON_23, TUE_24 = date(2026, 11, 23), date(2026, 11, 24)


def sent_on(order, day):
    moment = timezone.make_aware(datetime.combine(day, time(10)))
    PurchaseOrder.objects.filter(pk=order.pk).update(sent_at=moment, ordered_on=day)
    order.refresh_from_db()
    return order


def reminder_mails(mailoutbox, order):
    return [mail for mail in mailoutbox if order.code in mail.subject]


@pytest.fixture
def thursday_order(sent_order):
    return sent_on(sent_order, THU_5)


@pytest.fixture
def promised_friday(thursday_order, buyer):
    line = thursday_order.lines.get()
    tracking.confirm(thursday_order, user=buyer, supplier_order_ref="AR-1", lines=[(line, FRI_20)])
    return thursday_order


def test_confirmation_is_requested_two_business_days_after_sending(thursday_order, mailoutbox):
    assert reminders.send_due_reminders(today=FRI_6) == 0
    assert reminders.send_due_reminders(today=MON_9) == 1
    [mail] = reminder_mails(mailoutbox, thursday_order)
    assert mail.to == ["salma@soturoul.tn"] and mail.cc == [thursday_order.buyer.email]
    event = OrderFollowUp.objects.get(event_type="CONFIRMATION_REQUESTED")
    assert (event.is_automatic, event.channel) == (True, "EMAIL")
    line = thursday_order.lines.get()
    assert line.reminder_count == 1


def test_reminder_three_days_before_the_promise(promised_friday, mailoutbox):
    assert reminders.send_due_reminders(today=MON_16) == 0
    assert reminders.send_due_reminders(today=TUE_17) == 1
    assert OrderFollowUp.objects.filter(event_type="REMINDER", is_automatic=True).count() == 1


def test_reminder_on_the_promised_day_then_every_two_business_days(promised_friday):
    sent = [
        reminders.send_due_reminders(today=day)
        for day in (TUE_17, WED_18, THU_19, FRI_20, MON_23, TUE_24)
    ]
    assert sent == [1, 0, 0, 1, 0, 1]


def test_rule_22_running_twice_the_same_day_sends_once(thursday_order, mailoutbox):
    assert reminders.send_due_reminders(today=MON_9) == 1
    assert reminders.send_due_reminders(today=MON_9) == 0
    assert len(reminder_mails(mailoutbox, thursday_order)) == 1
    assert OrderFollowUp.objects.filter(event_type="CONFIRMATION_REQUESTED").count() == 1


def test_one_email_per_order_groups_its_lines(
    make_approved, site, bearing, make_item, local, buyer, condition, store, mailoutbox
):
    seal = make_item("Joint torique 40x3", "4.000")
    first = make_approved(site, bearing, "10")
    second = make_approved(site, seal, "6", "4")
    order = orders.from_request_lines(
        [*first.lines.all(), *second.lines.all()], supplier=local, user=buyer
    )
    order = sent_on(orders.send(order, user=buyer, notify_supplier=False), THU_5)
    assert reminders.send_due_reminders(today=MON_9) == 1
    assert len(reminder_mails(mailoutbox, order)) == 1
    assert OrderFollowUp.objects.filter(event_type="CONFIRMATION_REQUESTED").count() == 2


def test_nothing_on_saturday(sent_order):
    sent_on(sent_order, WED_4)
    assert reminders.send_due_reminders(today=SAT_7) == 0
    assert reminders.send_due_reminders(today=MON_9) == 1


def test_nothing_for_draft_cancelled_closed_or_received_orders(
    order, make_approved, site, bearing, local, buyer
):
    PurchaseOrder.objects.filter(pk=order.pk).update(
        sent_at=timezone.make_aware(datetime.combine(THU_5, time(10)))
    )
    assert reminders.send_due_reminders(today=MON_9) == 0  # brouillon
    for status in ("CANCELLED", "CLOSED", "RECEIVED"):
        PurchaseOrder.objects.filter(pk=order.pk).update(status=status)
        assert reminders.send_due_reminders(today=MON_9) == 0


def test_nothing_when_disabled_in_the_organisation_settings(thursday_order, org):
    org.settings = {"purchase_reminders": {"enabled": False}}
    org.save(update_fields=["settings"])
    assert reminders.send_due_reminders(today=MON_9) == 0


def test_escalation_after_three_reminders_once(thursday_order, buyer, site, org, make_member):
    boss = make_member("maintenance_manager", site)
    chief = Employee.objects.create(
        organisation=org, site=site, employee_number="M0001", first_name="Amel",
        last_name="Gharbi", user=boss,
    )  # fmt: skip
    Employee.objects.create(
        organisation=org, site=site, employee_number="M0002", first_name="Sami",
        last_name="Jlassi", user=buyer, manager=chief,
    )  # fmt: skip
    counts = [reminders.send_due_reminders(today=day) for day in (MON_9, WED_11, FRI_13, TUE_17)]
    assert counts == [1, 1, 1, 1]
    assert OrderFollowUp.objects.filter(event_type="ESCALATED").count() == 1
    recipients = Notification.objects.filter(event_type="PO_LATE").values_list(
        "recipient", flat=True
    )
    assert list(recipients) == [boss.pk]


def test_confirmation_resets_the_reminder_count(thursday_order, buyer):
    reminders.send_due_reminders(today=MON_9)
    line = thursday_order.lines.get()
    tracking.confirm(thursday_order, user=buyer, supplier_order_ref="AR-3", lines=[(line, FRI_20)])
    line.refresh_from_db()
    assert line.reminder_count == 0


def test_next_reminder_date(thursday_order):
    line = thursday_order.lines.select_related("purchase_order__organisation").get()
    assert reminders.next_reminder_on(line, today=FRI_6) == MON_9
    reminders.send_due_reminders(today=MON_9)
    line = thursday_order.lines.select_related("purchase_order__organisation").get()
    assert reminders.next_reminder_on(line, today=MON_9) == WED_11


def test_remind_now_sends_and_logs_a_manual_reminder(
    api_client, buyer, sent_order, mailoutbox, django_capture_on_commit_callbacks
):
    api_client.force_authenticate(buyer)
    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(
            f"/api/v1/purchase-orders/{sent_order.pk}/remind/",
            {"comment": "Merci de confirmer la date"},
            format="json",
        )
    assert response.status_code == 200, response.json()
    assert len(reminder_mails(mailoutbox, sent_order)) == 1
    event = OrderFollowUp.objects.get(event_type="REMINDER")
    assert (event.is_automatic, event.channel, event.comment) == (
        False,
        "EMAIL",
        "Merci de confirmer la date",
    )
    assert response.json()["lines"][0]["reminder_count"] == 1


def test_storekeeper_cannot_remind(api_client, storekeeper, sent_order):
    api_client.force_authenticate(storekeeper)
    response = api_client.post(f"/api/v1/purchase-orders/{sent_order.pk}/remind/", {})
    assert response.status_code == 403


def test_audit_69_a_mail_failure_does_not_stop_the_other_reminders(
    make_approved, site, bearing, make_item, local, buyer, condition, store, mailoutbox, monkeypatch
):
    from django.core.mail import EmailMessage

    seal = make_item("Joint torique 40x3", "4.000")
    first = sent_on(
        orders.send(
            orders.from_request_lines(
                list(make_approved(site, bearing, "10").lines.all()), supplier=local, user=buyer
            ),
            user=buyer,
            notify_supplier=False,
        ),
        THU_5,
    )
    second = sent_on(
        orders.send(
            orders.from_request_lines(
                list(make_approved(site, seal, "6", "4").lines.all()), supplier=local, user=buyer
            ),
            user=buyer,
            notify_supplier=False,
        ),
        THU_5,
    )
    original = EmailMessage.send
    calls = {"count": 0}

    def flaky(self, *args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            raise OSError("SMTP indisponible")
        return original(self, *args, **kwargs)

    monkeypatch.setattr(EmailMessage, "send", flaky)
    assert reminders.send_due_reminders(today=MON_9) == 1
    assert len(reminder_mails(mailoutbox, first)) + len(reminder_mails(mailoutbox, second)) == 1
    assert OrderFollowUp.objects.filter(event_type="CONFIRMATION_REQUESTED").count() == 1
