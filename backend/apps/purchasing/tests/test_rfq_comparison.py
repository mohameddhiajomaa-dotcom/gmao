"""Lot 21.1 (E76) : tableau comparatif des offres (prix en TND, délais, conditions, classement)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.purchasing.services import rfq_comparison, rfqs

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def seal(make_item):
    return make_item("Joint vérin Ø80", "60.000")


@pytest.fixture
def rfq(site, bearing, seal, local, importer, buyer):
    rfq = rfqs.create(
        site=site,
        user=buyer,
        items=[{"item": bearing, "quantity": D(20)}, {"item": seal, "quantity": D(4)}],
        suppliers=[local, importer],
    )
    return rfqs.send(rfq, user=buyer, notify=False)


def _quote(rfq, supplier, prices, buyer, **header):
    lines = rfq.lines.order_by("position")
    return rfqs.record_quote(
        rfq.suppliers.get(supplier=supplier),
        user=buyer,
        lines=[
            {"rfq_line": line, "unit_price": D(price)}
            for line, price in zip(lines, prices, strict=False)
            if price is not None
        ],
        **header,
    )


def _column(result, supplier):
    return next(row for row in result["suppliers"] if row["supplier"] == supplier.pk)


def _cell(result, index, supplier):
    columns = [row["supplier"] for row in result["suppliers"]]
    return result["lines"][index]["cells"][columns.index(supplier.pk)]


def test_prices_converted_and_best_price_flagged(rfq, local, importer, buyer):
    _quote(rfq, local, ["21.5", "64"], buyer, shipping_fee=D(15), lead_time_days=5)
    _quote(rfq, importer, ["6", "20"], buyer, shipping_fee=D(10), exchange_rate=D("3.4"))
    result = rfq_comparison.compare(rfq)
    bearing_import = _cell(result, 0, importer)
    assert bearing_import["unit_price_tnd"] == D("20.4000")
    assert bearing_import["amount_tnd"] == D("408.000")
    assert bearing_import["best_price"] is True
    assert _cell(result, 0, local)["best_price"] is False
    assert _cell(result, 1, local)["best_price"] is True
    assert _cell(result, 0, local)["lead_time_days"] == 5
    assert _column(result, local)["total_tnd"] == D("701.000")
    assert _column(result, importer)["total"] == D("210.000")
    assert _column(result, importer)["total_tnd"] == D("714.000")
    assert _column(result, local)["best_total"] is True
    assert _column(result, importer)["best_total"] is False


def test_partial_quote_not_complete_and_out_of_best_total(
    rfq, local, make_supplier, buyer, django_capture_on_commit_callbacks
):
    cheap = make_supplier("CHEAP", "Distrib. B", email="b@distrib.example")
    row = rfqs.add_supplier(rfq, cheap, user=buyer)
    rfqs.send_to(row, user=buyer, notify=False)
    _quote(rfq, local, ["21.5", "64"], buyer, shipping_fee=D(15))
    _quote(rfq, cheap, ["19.8", None], buyer)
    result = rfq_comparison.compare(rfq)
    partial = _column(result, cheap)
    assert partial["complete"] is False and partial["quoted_lines"] == 1
    assert partial["total_tnd"] == D("396.000")
    assert partial["best_total"] is False
    assert _column(result, local)["best_total"] is True
    assert _cell(result, 1, cheap) is None


def test_missing_rate_gives_no_tnd_and_no_best_total(rfq, local, importer, buyer):
    _quote(rfq, local, ["21.5", "64"], buyer)
    _quote(rfq, importer, ["1", "1"], buyer)
    result = rfq_comparison.compare(rfq)
    column = _column(result, importer)
    assert column["quote"]["exchange_rate"] is None
    assert column["total"] == D("24.000") and column["total_tnd"] is None
    assert column["best_total"] is False
    assert _cell(result, 0, importer)["unit_price_tnd"] is None
    assert _cell(result, 0, importer)["best_price"] is False
    assert _cell(result, 0, local)["best_price"] is True


def test_expired_quote_flagged(rfq, local, buyer):
    yesterday = timezone.localdate() - timedelta(days=1)
    _quote(
        rfq,
        local,
        ["21.5", "64"],
        buyer,
        received_on=yesterday - timedelta(days=5),
        valid_until=yesterday,
    )
    assert _column(rfq_comparison.compare(rfq), local)["quote"]["expired"] is True


def test_global_rank_or_no_history(rfq, local, importer, buyer, monkeypatch):
    from apps.purchasing.services import ranking

    monkeypatch.setattr(
        ranking,
        "rank_suppliers",
        lambda organisation, start, end: [{"supplier": local.pk, "rank": 2, "total": 0.82}],
    )
    result = rfq_comparison.compare(rfq)
    assert _column(result, local)["rank"] == 2
    assert _column(result, local)["score"] == 82
    assert _column(result, local)["no_history"] is False
    assert _column(result, importer)["rank"] is None
    assert _column(result, importer)["no_history"] is True


def test_gap_to_request_estimate(make_approved, site, bearing, local, buyer):
    request = make_approved(site, bearing, quantity="10", price="20")
    rfq = rfqs.create(
        site=site, user=buyer, request_lines=list(request.lines.all()), suppliers=[local]
    )
    rfqs.send(rfq, user=buyer, notify=False)
    _quote(rfq, local, ["21.5"], buyer)
    result = rfq_comparison.compare(rfq)
    line = result["lines"][0]
    assert line["estimated_unit_price"] == D("20.0000")
    assert line["request_codes"] == [request.code]
    assert _cell(result, 0, local)["gap_percent"] == D("7.5")
