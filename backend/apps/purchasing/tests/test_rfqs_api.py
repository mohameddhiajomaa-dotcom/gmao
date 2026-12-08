"""Lot 21.1 (E76) : API des demandes de prix et des offres."""

from decimal import Decimal

import pytest

from apps.purchasing.models import PurchaseOrder
from apps.purchasing.services import rfqs

pytestmark = pytest.mark.django_db
URL = "/api/v1/rfqs/"
D = Decimal


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


@pytest.fixture
def request_line(make_approved, site, bearing, store):
    return make_approved(site, bearing, quantity="10").lines.get()


def test_buyer_full_flow_through_the_api(
    api_client, buyer, site, request_line, local, importer, django_capture_on_commit_callbacks
):
    created = call(
        api_client,
        buyer,
        "post",
        URL,
        {"site": str(site.pk), "request_line_ids": [str(request_line.pk)], "notes": "Urgent"},
    )
    assert created.status_code == 201, created.data
    rfq_id = created.data["id"]
    assert created.data["code"].startswith("DP-")
    assert created.data["lines"][0]["request_codes"] == [request_line.purchase_request.code]
    for supplier in (local, importer):
        added = call(
            api_client, buyer, "post", f"{URL}{rfq_id}/suppliers/", {"supplier": str(supplier.pk)}
        )
        assert added.status_code == 200, added.data
    with django_capture_on_commit_callbacks(execute=False):
        sent = call(api_client, buyer, "post", f"{URL}{rfq_id}/send/")
    assert sent.status_code == 200, sent.data
    assert sent.data["status"] == "SENT" and sent.data["invited"] == 2
    line_id = str(sent.data["lines"][0]["id"])
    rows = {str(row["supplier"]): str(row["id"]) for row in sent.data["suppliers"]}
    for supplier, price, extra in (
        (local, "21.5", {}),
        (importer, "6", {"exchange_rate": "3.4", "incoterm": "CIP"}),
    ):
        quoted = call(
            api_client,
            buyer,
            "post",
            f"{URL}{rfq_id}/quotes/",
            {
                "rfq_supplier": rows[str(supplier.pk)],
                "lines": [{"rfq_line": line_id, "unit_price": price}],
                **extra,
            },
        )
        assert quoted.status_code == 200, quoted.data
    assert quoted.data["responses"] == 2
    comparison = call(api_client, buyer, "get", f"{URL}{rfq_id}/comparison/")
    assert comparison.status_code == 200
    cells = comparison.data["lines"][0]["cells"]
    best = next(cell for cell in cells if cell["best_price"])
    assert best["unit_price_tnd"] == "20.4000"
    selected = call(api_client, buyer, "post", f"/api/v1/quotes/{best['quote']}/select/", {})
    assert selected.status_code == 200, selected.data
    assert selected.data["purchase_order_code"].startswith("BC-")
    assert selected.data["rfq_status"] == "CLOSED"
    order = PurchaseOrder.objects.get(pk=selected.data["purchase_order"])
    detail = call(api_client, buyer, "get", f"/api/v1/purchase-orders/{order.pk}/")
    assert detail.data["rfq_code"] == created.data["code"]
    final = call(api_client, buyer, "get", f"{URL}{rfq_id}/")
    assert [row["code"] for row in final.data["purchase_orders"]] == [order.code]


def test_manager_reads_but_cannot_create(api_client, make_member, site, buyer, bearing):
    manager = make_member("maintenance_manager", site)
    rfq = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(2)}])
    listing = call(api_client, manager, "get", URL)
    assert listing.status_code == 200
    assert [row["id"] for row in listing.data["results"]] == [str(rfq.pk)]
    refused = call(
        api_client,
        manager,
        "post",
        URL,
        {"site": str(site.pk), "items": [{"item": str(bearing.pk), "quantity": "1"}]},
    )
    assert refused.status_code == 403
    assert call(api_client, manager, "post", f"{URL}{rfq.pk}/send/").status_code == 403


def test_storekeeper_has_no_access(api_client, storekeeper):
    assert call(api_client, storekeeper, "get", URL).status_code == 403


def test_other_site_hidden(api_client, make_member, site, other_site, buyer, bearing):
    rfq = rfqs.create(site=other_site, user=buyer, items=[{"item": bearing, "quantity": D(2)}])
    local_buyer = make_member("buyer", site)
    assert call(api_client, local_buyer, "get", URL).data["results"] == []
    assert call(api_client, local_buyer, "get", f"{URL}{rfq.pk}/").status_code == 404
    refused = call(
        api_client,
        local_buyer,
        "post",
        URL,
        {"site": str(other_site.pk), "items": [{"item": str(bearing.pk), "quantity": "1"}]},
    )
    assert refused.status_code == 400


def test_pdf_endpoint_returns_pdf(api_client, buyer, site, bearing, local):
    rfq = rfqs.create(
        site=site, user=buyer, items=[{"item": bearing, "quantity": D(2)}], suppliers=[local]
    )
    row = rfq.suppliers.get()
    response = call(api_client, buyer, "get", f"{URL}{rfq.pk}/suppliers/{row.pk}/pdf/")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"


def test_order_and_request_line_show_the_rfq(api_client, buyer, site, request_line, local):
    rfq = rfqs.create(site=site, user=buyer, request_lines=[request_line])
    detail = call(
        api_client, buyer, "get", f"/api/v1/purchase-requests/{request_line.purchase_request_id}/"
    )
    assert detail.data["lines"][0]["open_rfq_code"] == rfq.code
    refused = call(
        api_client,
        buyer,
        "post",
        "/api/v1/purchase-orders/from-requests/",
        {"line_ids": [str(request_line.pk)], "supplier": str(local.pk)},
    )
    assert refused.status_code == 400
    assert rfq.code in str(refused.data)


def test_open_and_overdue_filters(api_client, buyer, site, bearing, local):
    from datetime import timedelta

    from django.utils import timezone

    late = rfqs.create(
        site=site, user=buyer, items=[{"item": bearing, "quantity": D(1)}], suppliers=[local]
    )
    rfqs.send(late, user=buyer, notify=False)
    rfqs.update(late, user=buyer, response_due_on=timezone.localdate() - timedelta(days=2))
    draft = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(1)}])
    overdue = call(api_client, buyer, "get", f"{URL}?overdue=true")
    assert [row["id"] for row in overdue.data["results"]] == [str(late.pk)]
    assert overdue.data["results"][0]["is_overdue"] is True
    opened = call(api_client, buyer, "get", f"{URL}?open=true")
    assert {row["id"] for row in opened.data["results"]} == {str(late.pk), str(draft.pk)}
