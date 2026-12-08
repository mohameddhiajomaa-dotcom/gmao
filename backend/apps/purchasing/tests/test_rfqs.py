"""Lot 21.1 (E76) : création des demandes de prix, lignes, fournisseurs, garde avec les BC."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.purchasing.models import PurchaseRequestStatus, RfqStatus
from apps.purchasing.services import orders, rfqs

pytestmark = pytest.mark.django_db
D = Decimal


def _lines(*requests):
    return [line for request in requests for line in request.lines.all()]


def test_create_groups_request_lines_of_the_same_item(make_approved, site, bearing, local, buyer):
    first = make_approved(site, bearing, quantity="10")
    second = make_approved(site, bearing, quantity="4")
    rfq = rfqs.create(site=site, user=buyer, request_lines=_lines(first, second), suppliers=[local])
    assert rfq.code.startswith("DP-")
    assert rfq.status == RfqStatus.DRAFT
    assert rfq.response_due_on is not None
    (line,) = rfq.lines.all()
    assert line.item == bearing
    assert line.quantity == D(14)
    assert line.request_lines.count() == 2
    assert [row.supplier for row in rfq.suppliers.all()] == [local]


def test_create_keeps_free_text_lines_apart(leader, site, buyer, local):
    from apps.purchasing.models import PurchaseRequest
    from apps.purchasing.services import requests as pr_services

    request = pr_services.create_request(
        user=leader,
        site=site,
        lines=[
            {"description": "Courroie spéciale A", "quantity": D(2), "estimated_unit_price": D(5)},
            {"description": "Courroie spéciale B", "quantity": D(3), "estimated_unit_price": D(5)},
        ],
    )
    PurchaseRequest.objects.filter(pk=request.pk).update(status="APPROVED")
    rfq = rfqs.create(site=site, user=buyer, request_lines=list(request.lines.all()))
    assert sorted(line.description for line in rfq.lines.all()) == [
        "Courroie spéciale A",
        "Courroie spéciale B",
    ]


def test_create_refuses_unapproved_ordered_or_other_site_lines(
    make_approved, site, other_site, bearing, local, buyer
):
    draft = make_approved(site, bearing)
    draft.status = PurchaseRequestStatus.DRAFT
    draft.save(update_fields=["status"])
    with pytest.raises(ValidationError, match="approuvée"):
        rfqs.create(site=site, user=buyer, request_lines=_lines(draft))

    ordered = make_approved(site, bearing)
    orders.from_request_lines(_lines(ordered), supplier=local, user=buyer)
    with pytest.raises(ValidationError, match="commandée"):
        rfqs.create(site=site, user=buyer, request_lines=_lines(ordered))

    elsewhere = make_approved(other_site, bearing)
    with pytest.raises(ValidationError, match="site"):
        rfqs.create(site=site, user=buyer, request_lines=_lines(elsewhere))


def test_request_line_in_one_open_rfq_only(make_approved, site, bearing, buyer):
    request = make_approved(site, bearing)
    first = rfqs.create(site=site, user=buyer, request_lines=_lines(request))
    with pytest.raises(ValidationError, match=first.code):
        rfqs.create(site=site, user=buyer, request_lines=_lines(request))
    assert rfqs.open_rfq_of(request.lines.get()) == first


def test_order_refuses_line_under_consultation(make_approved, site, bearing, local, buyer):
    request = make_approved(site, bearing)
    rfq = rfqs.create(site=site, user=buyer, request_lines=_lines(request))
    with pytest.raises(ValidationError, match=rfq.code):
        orders.from_request_lines(_lines(request), supplier=local, user=buyer)


def test_cancelled_rfq_releases_request_lines(make_approved, site, bearing, local, buyer):
    request = make_approved(site, bearing)
    rfq = rfqs.create(site=site, user=buyer, request_lines=_lines(request))
    with pytest.raises(ValidationError):
        rfqs.cancel(rfq, user=buyer, reason="  ")
    rfqs.cancel(rfq, user=buyer, reason="Besoin reporté")
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.CANCELLED
    assert rfqs.open_rfq_of(request.lines.get()) is None
    order = orders.from_request_lines(_lines(request), supplier=local, user=buyer)
    assert order.lines.count() == 1


def test_blocked_supplier_refused_under_evaluation_accepted(make_supplier, site, bearing, buyer):
    rfq = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(5)}])
    blocked = make_supplier("BLK", "Bloqué SARL", status="BLOCKED")
    with pytest.raises(BusinessRuleError):
        rfqs.add_supplier(rfq, blocked, user=buyer)
    newcomer = make_supplier("NEW", "Nouveau SARL", status="UNDER_EVALUATION")
    row = rfqs.add_supplier(rfq, newcomer, user=buyer)
    assert row.supplier == newcomer
    with pytest.raises(ValidationError):
        rfqs.add_supplier(rfq, newcomer, user=buyer)


def test_direct_line_needs_an_active_item(make_item, site, bearing, buyer):
    retired = make_item("Ancien joint")
    retired.delete()  # suppression logique : l'article n'est plus au catalogue
    with pytest.raises(ValidationError):
        rfqs.create(site=site, user=buyer, items=[{"item": retired, "quantity": D(1)}])
    with pytest.raises(ValidationError):
        rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(0)}])
    with pytest.raises(ValidationError):
        rfqs.create(site=site, user=buyer)


def test_draft_lines_and_suppliers_are_editable(make_approved, site, bearing, local, buyer):
    rfq = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(5)}])
    request = make_approved(site, bearing)
    rfqs.add_lines(rfq, user=buyer, request_lines=_lines(request))
    assert rfq.lines.count() == 2
    rfqs.remove_line(rfq.lines.order_by("position").first(), user=buyer)
    assert rfq.lines.count() == 1
    row = rfqs.add_supplier(rfq, local, user=buyer)
    rfqs.remove_supplier(row, user=buyer)
    assert not rfq.suppliers.exists()


def test_suggestions_follow_purchase_conditions(site, bearing, local, buyer, condition):
    rfq = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(5)}])
    suggestions = rfqs.suggest_suppliers(rfq)
    assert [row["supplier"] for row in suggestions] == [local.pk]
    assert suggestions[0]["items"] == 1
    assert suggestions[0]["consulted"] is False
