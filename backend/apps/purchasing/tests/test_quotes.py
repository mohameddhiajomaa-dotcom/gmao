"""Lot 21.1 (E76) : saisie des offres des fournisseurs consultés."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import ItemEquivalence
from apps.purchasing.models import InvitationStatus, QuoteLine, QuoteStatus
from apps.purchasing.services import orders, rfqs

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def rfq(site, bearing, make_item, local, importer, buyer):
    seal = make_item("Joint vérin Ø80", "60.000")
    rfq = rfqs.create(
        site=site,
        user=buyer,
        items=[{"item": bearing, "quantity": D(20)}, {"item": seal, "quantity": D(4)}],
        suppliers=[local, importer],
    )
    return rfqs.send(rfq, user=buyer, notify=False)


def _row(rfq, supplier):
    return rfq.suppliers.get(supplier=supplier)


def _first(rfq):
    return rfq.lines.order_by("position").first()


def test_record_quote_sets_responded_and_lines(rfq, local, buyer):
    quote = rfqs.record_quote(
        _row(rfq, local),
        user=buyer,
        reference="OF-778",
        lead_time_days=5,
        shipping_fee=D("15"),
        lines=[{"rfq_line": _first(rfq), "unit_price": D("21.5")}],
    )
    assert quote.status == QuoteStatus.RECEIVED
    assert quote.currency == "TND" and quote.exchange_rate == 1
    assert quote.received_on is not None
    [line] = quote.lines.all()
    assert line.unit_price == D("21.5") and line.quantity == D(20)
    assert _row(rfq, local).status == InvitationStatus.RESPONDED


def test_quote_currency_defaults_and_rate_proposed_from_last_order(
    rfq, importer, buyer, make_approved, site, bearing
):
    quote = rfqs.record_quote(
        _row(rfq, importer), user=buyer, lines=[{"rfq_line": _first(rfq), "unit_price": D("6")}]
    )
    assert quote.currency == "EUR" and quote.exchange_rate is None

    request = make_approved(site, bearing)
    order = orders.from_request_lines(list(request.lines.all()), supplier=importer, user=buyer)
    orders.update_order(order, user=buyer, exchange_rate=D("3.4"))
    orders.send(order, user=buyer, notify_supplier=False)
    quote = rfqs.record_quote(
        _row(rfq, importer), user=buyer, lines=[{"rfq_line": _first(rfq), "unit_price": D("6")}]
    )
    assert quote.exchange_rate == D("3.4")
    quote = rfqs.record_quote(
        _row(rfq, importer),
        user=buyer,
        exchange_rate=D("3.35"),
        lines=[{"rfq_line": _first(rfq), "unit_price": D("6")}],
    )
    assert quote.exchange_rate == D("3.35")


def test_quote_replaced_until_a_line_is_awarded(rfq, local, buyer):
    row = _row(rfq, local)
    first = rfqs.record_quote(row, user=buyer, lines=[{"rfq_line": _first(rfq), "unit_price": 20}])
    second = rfqs.record_quote(
        row, user=buyer, lines=[{"rfq_line": _first(rfq), "unit_price": D("19.5")}]
    )
    assert first.pk == second.pk
    assert [line.unit_price for line in second.lines.all()] == [D("19.5")]
    QuoteLine.objects.filter(quote=second).update(awarded=True)
    with pytest.raises(BusinessRuleError):
        rfqs.record_quote(row, user=buyer, lines=[{"rfq_line": _first(rfq), "unit_price": 18}])


def test_equivalent_must_be_declared(rfq, local, buyer, bearing, make_item):
    other = make_item("Roulement 6205-2Z")
    line = {"rfq_line": _first(rfq), "unit_price": D("17"), "offered_item": other}
    with pytest.raises(ValidationError, match="équivalen"):
        rfqs.record_quote(_row(rfq, local), user=buyer, lines=[line])
    ItemEquivalence.objects.create(
        item=other, equivalent_item=bearing, interchangeability="TOTAL", two_way=True
    )
    quote = rfqs.record_quote(_row(rfq, local), user=buyer, lines=[line])
    assert quote.lines.get().offered_item == other


def test_quote_refused_on_draft_or_closed_rfq(site, bearing, local, buyer):
    draft = rfqs.create(
        site=site, user=buyer, items=[{"item": bearing, "quantity": D(1)}], suppliers=[local]
    )
    with pytest.raises(BusinessRuleError):
        rfqs.record_quote(
            draft.suppliers.get(),
            user=buyer,
            lines=[{"rfq_line": draft.lines.get(), "unit_price": 1}],
        )


def test_quote_lines_are_checked(rfq, local, buyer, site, bearing):
    row = _row(rfq, local)
    with pytest.raises(ValidationError):
        rfqs.record_quote(row, user=buyer, lines=[])
    with pytest.raises(ValidationError):
        rfqs.record_quote(row, user=buyer, lines=[{"rfq_line": _first(rfq), "unit_price": -1}])
    with pytest.raises(ValidationError):
        rfqs.record_quote(
            row,
            user=buyer,
            lines=[
                {"rfq_line": _first(rfq), "unit_price": 1},
                {"rfq_line": _first(rfq), "unit_price": 2},
            ],
        )
    other = rfqs.create(site=site, user=buyer, items=[{"item": bearing, "quantity": D(1)}])
    with pytest.raises(ValidationError):
        rfqs.record_quote(row, user=buyer, lines=[{"rfq_line": other.lines.get(), "unit_price": 1}])
