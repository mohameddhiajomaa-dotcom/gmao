"""Lot 21.1 (E76) : envoi des demandes de prix (PDF par e-mail), relance, déclin."""

from decimal import Decimal

import pytest
from django.core import mail
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Company
from apps.purchasing.models import InvitationStatus, RfqStatus
from apps.purchasing.services import pdf, rfqs

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def rfq(site, bearing, local, importer, buyer, condition):
    return rfqs.create(
        site=site,
        user=buyer,
        items=[{"item": bearing, "quantity": D(20)}],
        suppliers=[local, importer],
    )


def test_send_marks_every_supplier_and_mails_each_one(
    rfq, buyer, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        rfqs.send(rfq, user=buyer)
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.SENT and rfq.sent_at is not None
    assert all(row.sent_at is not None for row in rfq.suppliers.all())
    assert sorted(message.to[0] for message in mail.outbox) == [
        "orders@skf.example",
        "salma@soturoul.tn",
    ]
    for message in mail.outbox:
        assert buyer.email in message.cc
        assert rfq.code in message.subject
        [(name, content, mimetype)] = message.attachments
        assert name.endswith(".pdf") and mimetype == "application/pdf" and content


def test_send_without_email(rfq, buyer, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        rfqs.send(rfq, user=buyer, notify=False)
    assert mail.outbox == []
    assert rfq.suppliers.filter(sent_at__isnull=True).count() == 0


def test_send_refuses_supplier_without_address_naming_it(rfq, make_supplier, buyer):
    silent = make_supplier("MUET", "Fournisseur Muet")
    rfqs.add_supplier(rfq, silent, user=buyer)
    with pytest.raises(BusinessRuleError, match="Fournisseur Muet"):
        rfqs.send(rfq, user=buyer)
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.DRAFT


def test_send_refuses_blocked_supplier(rfq, importer, buyer):
    Company.objects.filter(pk=importer.pk).update(status="BLOCKED")
    with pytest.raises(BusinessRuleError, match="SKF Europe"):
        rfqs.send(rfq, user=buyer)


def test_send_needs_lines_suppliers_and_a_due_date(site, bearing, buyer, local):
    empty = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(1)}])
    with pytest.raises(ValidationError):
        rfqs.send(empty, user=buyer)
    rfqs.add_supplier(empty, local, user=buyer)
    rfqs.update(empty, user=buyer, response_due_on=None)
    with pytest.raises(ValidationError):
        rfqs.send(empty, user=buyer)


def test_pdf_shows_neither_prices_nor_other_suppliers(rfq, local, condition):
    html = pdf.rfq_html(rfq.suppliers.get(supplier=local))
    assert rfq.code in html and "Sotu Roulements" in html
    assert "SKF Europe" not in html
    assert "18,5" not in html and "18.5" not in html
    assert pdf.rfq_pdf(rfq.suppliers.get(supplier=local)).startswith(b"%PDF")


def test_send_to_late_supplier_then_reminder_counts(
    rfq, buyer, make_supplier, django_capture_on_commit_callbacks
):
    rfqs.send(rfq, user=buyer, notify=False)
    late = make_supplier("LATE", "Arrivé Tard", email="devis@tard.example")
    row = rfqs.add_supplier(rfq, late, user=buyer)
    with django_capture_on_commit_callbacks(execute=True):
        row = rfqs.send_to(row, user=buyer)
    assert row.sent_at is not None and row.reminder_count == 0
    assert [message.to for message in mail.outbox] == [["devis@tard.example"]]
    with django_capture_on_commit_callbacks(execute=True):
        row = rfqs.send_to(row, user=buyer)
    assert row.reminder_count == 1 and row.last_sent_at is not None
    assert len(mail.outbox) == 2


def test_reminder_refused_once_blocked(rfq, local, buyer):
    rfqs.send(rfq, user=buyer, notify=False)
    Company.objects.filter(pk=local.pk).update(status="BLOCKED")
    with pytest.raises(BusinessRuleError):
        rfqs.send_to(rfq.suppliers.get(supplier=local), user=buyer)


def test_decline_needs_a_reason(rfq, local, buyer):
    rfqs.send(rfq, user=buyer, notify=False)
    row = rfq.suppliers.get(supplier=local)
    with pytest.raises(ValidationError):
        rfqs.decline(row, user=buyer, reason="")
    row = rfqs.decline(row, user=buyer, reason="Article plus fabriqué")
    assert row.status == InvitationStatus.DECLINED
    with pytest.raises(BusinessRuleError):
        rfqs.send_to(row, user=buyer)
