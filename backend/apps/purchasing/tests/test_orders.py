from decimal import Decimal

import pytest
from django.core import mail
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.purchasing.models import PriceHistory, PurchaseRequest
from apps.purchasing.services import orders, pdf
from apps.purchasing.services import requests as pr_services

pytestmark = pytest.mark.django_db
D = Decimal


def test_an_order_from_two_approved_requests(make_approved, site, bearing, local, buyer, condition):
    first = make_approved(site, bearing, "10")
    second = make_approved(site, bearing, "5")
    lines = [*first.lines.all(), *second.lines.all()]
    po = orders.from_request_lines(lines, supplier=local, user=buyer)
    assert po.code.startswith("BC-")
    assert (po.status, po.currency, po.exchange_rate) == ("DRAFT", "TND", D("1"))
    assert sorted(line.unit_price for line in po.lines.all()) == [D("18.5000")] * 2
    for request in (first, second):
        request.refresh_from_db()
        assert request.status == "ORDERED"
    with pytest.raises(ValidationError):
        orders.from_request_lines([first.lines.first()], supplier=local, user=buyer)


def test_lines_of_two_sites_refused(make_approved, site, other_site, bearing, local, buyer):
    here = make_approved(site, bearing)
    there = make_approved(other_site, bearing)
    with pytest.raises(ValidationError):
        orders.from_request_lines(
            [here.lines.first(), there.lines.first()], supplier=local, user=buyer
        )


def test_totals(order):
    order.refresh_from_db()
    assert (order.total_excl_tax, order.total_tax) == (D("185.000"), D("35.150"))


def test_sending_emails_the_pdf(order, buyer, condition, django_capture_on_commit_callbacks):
    line = order.lines.first()
    line.unit_price = D("17.9")
    orders.save_line(line, user=buyer)
    with django_capture_on_commit_callbacks(execute=True):
        orders.send(order, user=buyer)
    order.refresh_from_db()
    assert order.status == "SENT" and order.sent_at is not None
    [message] = mail.outbox
    assert message.to == ["salma@soturoul.tn"]
    assert buyer.email in message.cc
    [(filename, content, mimetype)] = message.attachments
    assert filename == f"{order.code}.pdf" and content.startswith(b"%PDF")
    condition.refresh_from_db()
    assert condition.unit_price == D("17.9000")
    last = PriceHistory.objects.filter(supplier_item=condition).last()
    assert (last.unit_price, last.source) == (D("17.9000"), "PURCHASE_ORDER")
    with pytest.raises(BusinessRuleError):
        orders.send(order, user=buyer)


def test_a_blocked_supplier_is_not_sent(order, buyer, local):
    type(local).objects.filter(pk=local.pk).update(status="BLOCKED")
    order.refresh_from_db()
    with pytest.raises(BusinessRuleError) as error:
        orders.send(order, user=buyer)
    assert error.value.code == "blocked_supplier"
    order.refresh_from_db()
    assert order.status == "DRAFT"


def test_a_foreign_currency_needs_a_rate(make_approved, site, bearing, importer, buyer):
    request = make_approved(site, bearing)
    po = orders.from_request_lines(list(request.lines.all()), supplier=importer, user=buyer)
    assert (po.currency, po.exchange_rate) == ("EUR", None)
    with pytest.raises(ValidationError) as error:
        orders.send(po, user=buyer)
    assert "exchange_rate" in error.value.message_dict


def test_no_address_refused(make_approved, site, bearing, make_supplier, buyer):
    silent = make_supplier("MUET", "Fournisseur sans adresse")
    request = make_approved(site, bearing)
    po = orders.from_request_lines(list(request.lines.all()), supplier=silent, user=buyer)
    with pytest.raises(BusinessRuleError) as error:
        orders.send(po, user=buyer)
    assert error.value.code == "no_address"


def test_cancelling_frees_the_request_lines(order, buyer, local):
    request_line = order.lines.first().request_lines.first()
    orders.cancel(order, user=buyer, reason="Erreur de fournisseur")
    order.refresh_from_db()
    request_line.refresh_from_db()
    assert order.status == "CANCELLED"
    assert request_line.purchase_order_line is None
    assert request_line.purchase_request.status == "APPROVED"
    again = orders.from_request_lines([request_line], supplier=local, user=buyer)
    assert again.lines.count() == 1


def test_the_pdf(api_client, order, buyer):
    assert pdf.purchase_order_pdf(order).startswith(b"%PDF")
    api_client.force_authenticate(buyer)
    response = api_client.get(f"/api/v1/purchase-orders/{order.pk}/pdf/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"


def test_the_storekeeper_reads_but_does_not_order(
    api_client, storekeeper, make_approved, site, bearing, local, order
):
    api_client.force_authenticate(storekeeper)
    assert api_client.get("/api/v1/purchase-orders/").json()["count"] == 1
    request = make_approved(site, bearing)
    response = api_client.post(
        "/api/v1/purchase-orders/from-requests/",
        {"line_ids": [str(request.lines.first().pk)], "supplier": str(local.pk)},
        format="json",
    )
    assert response.status_code == 403


def test_the_buyer_builds_and_edits_a_draft_through_the_api(
    api_client, buyer, make_approved, site, bearing, local, condition
):
    request = make_approved(site, bearing)
    api_client.force_authenticate(buyer)
    response = api_client.post(
        "/api/v1/purchase-orders/from-requests/",
        {"line_ids": [str(request.lines.first().pk)], "supplier": str(local.pk)},
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["recipients"] == ["salma@soturoul.tn"]
    [line] = body["lines"]
    assert line["request_codes"] == [request.code]
    url = f"/api/v1/purchase-orders/{body['id']}/lines/{line['id']}/"
    assert api_client.patch(url, {"unit_price": "20"}, format="json").status_code == 200
    order = api_client.get(f"/api/v1/purchase-orders/{body['id']}/").json()
    assert (order["total_excl_tax"], order["total_tax"]) == ("200.000", "38.000")
    assert api_client.delete(url).status_code == 204
    request.refresh_from_db()
    assert request.status == "APPROVED"
    assert request.lines.first().purchase_order_line is None


def test_sending_without_email(order, buyer, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        orders.send(order, user=buyer, notify_supplier=False)
    order.refresh_from_db()
    assert order.status == "SENT"
    assert mail.outbox == []


def test_a_request_partly_on_an_order_cannot_be_cancelled(
    leader, site, bearing, make_item, local, buyer
):
    seal = make_item("Joint à lèvre 25x52x7", "4.000")
    request = pr_services.create_request(
        user=leader,
        site=site,
        lines=[
            {"item": bearing, "quantity": D(2), "estimated_unit_price": D(20)},
            {"item": seal, "quantity": D(4), "estimated_unit_price": D(4)},
        ],
    )
    PurchaseRequest.objects.filter(pk=request.pk).update(status="APPROVED")
    request.refresh_from_db()
    orders.from_request_lines([request.lines.get(item=bearing)], supplier=local, user=buyer)
    request.refresh_from_db()
    assert request.status == "APPROVED"
    with pytest.raises(BusinessRuleError) as error:
        pr_services.cancel(request, user=leader)
    assert error.value.code == "ordered_lines"
