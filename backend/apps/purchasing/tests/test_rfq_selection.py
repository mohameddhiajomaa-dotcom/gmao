"""Lot 21.1 (E76) : retenir une offre → BC brouillon (lignes de DA) et conditions d'achat."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Company
from apps.inventory.models import ItemEquivalence
from apps.purchasing.models import (
    PriceHistory,
    PriceSource,
    PurchaseOrder,
    PurchaseRequestStatus,
    QuoteStatus,
    RfqStatus,
    SupplierItem,
)
from apps.purchasing.services import orders, rfqs

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def seal(make_item):
    return make_item("Joint vérin Ø80", "60.000")


@pytest.fixture
def requests(make_approved, site, bearing, seal):
    return make_approved(site, bearing, quantity="10"), make_approved(site, seal, quantity="4")


@pytest.fixture
def rfq(requests, site, local, importer, buyer, store):
    lines = [line for request in requests for line in request.lines.all()]
    rfq = rfqs.create(site=site, user=buyer, request_lines=lines, suppliers=[local, importer])
    return rfqs.send(rfq, user=buyer, notify=False)


def _lines(rfq):
    return list(rfq.lines.order_by("position"))


def _quote(rfq, supplier, prices, buyer, **header):
    return rfqs.record_quote(
        rfq.suppliers.get(supplier=supplier),
        user=buyer,
        lines=[
            {"rfq_line": line, "unit_price": D(price)}
            for line, price in zip(_lines(rfq), prices, strict=False)
            if price is not None
        ],
        **header,
    )


def test_select_creates_draft_order_with_quote_terms(rfq, requests, local, importer, buyer):
    _quote(rfq, local, ["21.5", "64"], buyer)
    quote = _quote(
        rfq,
        importer,
        ["6", "20"],
        buyer,
        exchange_rate=D("3.4"),
        incoterm="cip",
        payment_terms="90 j fin de mois",
        shipping_fee=D(10),
        reference="Q-2026-118",
    )
    result = rfqs.select(quote, user=buyer)
    order = result["purchase_order"]
    assert order.status == "DRAFT" and order.supplier == importer and order.quote == quote
    assert (order.currency, order.exchange_rate) == ("EUR", D("3.4"))
    assert (order.incoterm, order.payment_terms, order.shipping_fee) == (
        "CIP",
        "90 j fin de mois",
        D(10),
    )
    assert "Q-2026-118" in order.notes and rfq.code in order.notes
    assert sorted(line.unit_price for line in order.lines.all()) == [D(6), D(20)]
    assert sorted(line.quantity_ordered for line in order.lines.all()) == [D(4), D(10)]
    for request in requests:
        request.refresh_from_db()
        assert request.status == PurchaseRequestStatus.ORDERED
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.CLOSED and rfq.closed_at is not None
    quote.refresh_from_db()
    assert quote.status == QuoteStatus.SELECTED
    assert rfq.quotes.get(rfq_supplier__supplier=local).status == QuoteStatus.REJECTED


def test_split_award_creates_two_orders_each_request_line_once(
    rfq, requests, local, importer, buyer
):
    local_quote = _quote(rfq, local, ["21.5", "64"], buyer, shipping_fee=D(15))
    import_quote = _quote(rfq, importer, ["6", "20"], buyer, exchange_rate=D("3.4"))
    bearing_line, seal_line = _lines(rfq)
    first = rfqs.select(import_quote, user=buyer, rfq_line_ids=[bearing_line.pk])
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.SENT
    second = rfqs.select(local_quote, user=buyer)
    assert [line.unit_price for line in second["purchase_order"].lines.all()] == [D(64)]
    assert second["purchase_order"].shipping_fee == D(15)
    assert first["purchase_order"].pk != second["purchase_order"].pk
    for request in requests:
        (line,) = request.lines.all()
        assert line.purchase_order_line_id is not None
    assert PurchaseOrder.objects.filter(quote__rfq=rfq).count() == 2
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.CLOSED


def test_direct_line_updates_condition_without_order(
    site, bearing, make_supplier, buyer, condition
):
    newcomer = make_supplier(
        "EMS", "Électro-Maintenance", status="UNDER_EVALUATION", email="devis@ems.example"
    )
    rfq = rfqs.create(
        site=site, user=buyer, items=[{"item": bearing, "quantity": D(5)}], suppliers=[newcomer]
    )
    rfqs.send(rfq, user=buyer, notify=False)
    quote = rfqs.record_quote(
        rfq.suppliers.get(),
        user=buyer,
        lead_time_days=9,
        lines=[{"rfq_line": rfq.lines.get(), "unit_price": D("17.2")}],
    )
    result = rfqs.select(quote, user=buyer)
    assert result["purchase_order"] is None
    row = SupplierItem.objects.get(item=bearing, supplier=newcomer)
    assert (row.unit_price, row.currency, row.lead_time_days) == (D("17.2"), "TND", 9)
    assert row.preference_rank == 2 and row.is_active
    history = PriceHistory.objects.get(supplier_item=row)
    assert history.source == PriceSource.QUOTE and history.source_object_id == quote.pk
    condition.refresh_from_db()
    assert condition.preference_rank == 1


def test_existing_condition_updated_and_reactivated(rfq, local, buyer, condition, bearing):
    SupplierItem.objects.filter(pk=condition.pk).update(is_active=False)
    quote = _quote(rfq, local, ["17.9", "64"], buyer)
    rfqs.select(quote, user=buyer)
    condition.refresh_from_db()
    assert condition.is_active and condition.unit_price == D("17.9")
    assert PriceHistory.objects.filter(
        supplier_item=condition, source=PriceSource.QUOTE, unit_price=D("17.9")
    ).exists()


def test_equivalent_is_ordered_and_conditioned(rfq, requests, local, buyer, bearing, make_item):
    other = make_item("Roulement 6205-2Z")
    ItemEquivalence.objects.create(item=bearing, equivalent_item=other, interchangeability="TOTAL")
    bearing_line, seal_line = _lines(rfq)
    quote = rfqs.record_quote(
        rfq.suppliers.get(supplier=local),
        user=buyer,
        lines=[{"rfq_line": bearing_line, "unit_price": D("16"), "offered_item": other}],
    )
    order = rfqs.select(quote, user=buyer)["purchase_order"]
    (line,) = order.lines.all()
    assert line.item == other
    assert line.supplier_item == SupplierItem.objects.get(item=other, supplier=local)
    (request_line,) = requests[0].lines.all()
    assert request_line.item == bearing and request_line.purchase_order_line == line


def test_select_refused_without_rate_or_blocked_supplier(rfq, local, importer, buyer):
    no_rate = _quote(rfq, importer, ["6", "20"], buyer)
    assert no_rate.exchange_rate is None
    with pytest.raises(ValidationError):
        rfqs.select(no_rate, user=buyer)
    quote = _quote(rfq, local, ["21.5", "64"], buyer)
    Company.objects.filter(pk=local.pk).update(status="BLOCKED")
    with pytest.raises(BusinessRuleError):
        rfqs.select(quote, user=buyer)


def test_select_refuses_awarded_or_unquoted_line(rfq, local, importer, buyer):
    bearing_line, seal_line = _lines(rfq)
    local_quote = _quote(rfq, local, ["21.5"], buyer)
    with pytest.raises(ValidationError):
        rfqs.select(local_quote, user=buyer, rfq_line_ids=[seal_line.pk])
    rfqs.select(local_quote, user=buyer)
    import_quote = _quote(rfq, importer, ["6", "20"], buyer, exchange_rate=D("3.4"))
    with pytest.raises(ValidationError):
        rfqs.select(import_quote, user=buyer, rfq_line_ids=[bearing_line.pk])
    order = rfqs.select(import_quote, user=buyer)["purchase_order"]
    assert [line.unit_price for line in order.lines.all()] == [D(20)]


def test_close_rejects_quotes_without_award(rfq, requests, local, importer, buyer):
    bearing_line, seal_line = _lines(rfq)
    local_quote = _quote(rfq, local, ["21.5", "64"], buyer)
    _quote(rfq, importer, ["6", "20"], buyer, exchange_rate=D("3.4"))
    rfqs.select(local_quote, user=buyer, rfq_line_ids=[bearing_line.pk])
    rfqs.close(rfq, user=buyer)
    rfq.refresh_from_db()
    assert rfq.status == RfqStatus.CLOSED
    assert rfq.quotes.get(rfq_supplier__supplier=local).status == QuoteStatus.SELECTED
    assert rfq.quotes.get(rfq_supplier__supplier=importer).status == QuoteStatus.REJECTED
    order = orders.from_request_lines(list(requests[1].lines.all()), supplier=local, user=buyer)
    assert order.lines.count() == 1


def test_cancel_refused_once_a_line_is_awarded(rfq, local, buyer):
    bearing_line, _ = _lines(rfq)
    quote = _quote(rfq, local, ["21.5", "64"], buyer)
    rfqs.select(quote, user=buyer, rfq_line_ids=[bearing_line.pk])
    with pytest.raises(BusinessRuleError):
        rfqs.cancel(rfq, user=buyer, reason="Plus besoin")
