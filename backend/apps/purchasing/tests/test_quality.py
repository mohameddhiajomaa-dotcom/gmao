"""Indicateurs de qualité par commande, par fournisseur et par article (lot 10.2, tâche 1)."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.models import Warehouse
from apps.inventory.services import warehouses
from apps.purchasing.models import PriceHistory, PurchaseOrder, SupplierItem
from apps.purchasing.services import orders, quality, receipts, tracking

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = timezone.localdate()
J = TODAY - timedelta(days=5)  # date promise du jeu connu


def at(day: date):
    return timezone.make_aware(datetime.combine(day, time(10)))


def backdate(order, day: date) -> PurchaseOrder:
    PurchaseOrder.objects.filter(pk=order.pk).update(sent_at=at(day), ordered_on=day)
    order.refresh_from_db()
    return order


@pytest.fixture
def seal(make_item):
    return make_item("Joint torique 40x3", "4.000")


@pytest.fixture
def make_order(make_approved, site, buyer, store):
    """BC envoyé le `sent` (par défaut il y a 20 jours) pour `lines` = [(article, quantité)]."""

    def make(
        supplier, lines, *, sent=TODAY - timedelta(days=20), where=None, price=None, rate=None
    ):
        requests = [make_approved(where or site, item, str(qty)) for item, qty in lines]
        request_lines = [line for request in requests for line in request.lines.all()]
        order = orders.from_request_lines(request_lines, supplier=supplier, user=buyer)
        for line in order.lines.all():
            if price is not None:
                line.unit_price = D(price)
                orders.save_line(line, user=buyer)
        if rate is not None:
            order.exchange_rate = D(rate)
            order.save(update_fields=["exchange_rate"])
        order = orders.send(order, user=buyer, notify_supplier=False)
        return backdate(order, sent)

    return make


def receive(order, line, received, accepted, day, user, **extra):
    data = {"line": line, "quantity_received": D(received), "quantity_accepted": D(accepted)}
    if D(accepted) < D(received):
        data.update(nc_type="QUALITY", nc_description="Défaut", **extra)
    return receipts.receive(order, user=user, lines=[data], received_at=at(day))


@pytest.fixture
def known(make_order, local, bearing, seal, buyer, storekeeper, condition):
    """BC de 2 lignes (10 et 4), promis le J ; 10 reçus à J−2 dont 8 acceptés, 4 reçus à J+3."""
    order = make_order(local, [(bearing, 10), (seal, 4)])
    first, second = order.lines.order_by("created_at")
    tracking.confirm(order, user=buyer, supplier_order_ref="AR-1", lines=[(first, J), (second, J)])
    receive(order, first, "10", "8", J - timedelta(days=2), storekeeper)
    receive(order, second, "4", "4", J + timedelta(days=3), storekeeper)
    order.refresh_from_db()
    return order


def test_order_quality_counts_conforming_and_on_time(known):
    result = quality.order_quality(known)
    totals = result["totals"]
    assert (totals["ordered"], totals["received"], totals["accepted"], totals["rejected"]) == (
        D(14),
        D(14),
        D(12),
        D(2),
    )
    assert (totals["on_time"], totals["late"], totals["remaining"]) == (D(10), D(4), D(2))
    assert totals["conformity_rate"] == pytest.approx(12 / 14, abs=1e-4)
    assert totals["on_time_rate"] == pytest.approx(10 / 14, abs=1e-4)
    assert totals["fill_rate"] == pytest.approx(12 / 14, abs=1e-4)
    assert result["open_nonconformities"] == 1
    first = result["lines"][0]
    assert (first["accepted"], first["rejected"], first["on_time"]) == (D(8), D(2), D(10))


def test_order_without_receipt_has_no_rates(make_order, local, bearing, condition):
    order = make_order(local, [(bearing, 5)])
    totals = quality.order_quality(order)["totals"]
    assert (totals["conformity_rate"], totals["on_time_rate"], totals["fill_rate"]) == (
        None,
        None,
        D(0),
    )


def test_rescheduling_does_not_hide_a_late_delivery(
    make_order, local, bearing, buyer, storekeeper, condition
):
    order = make_order(local, [(bearing, 10)])
    line = order.lines.get()
    tracking.confirm(order, user=buyer, supplier_order_ref="AR-2", lines=[(line, J)])
    line.refresh_from_db()
    tracking.reschedule(line, user=buyer, new_date=J + timedelta(days=5), reason="Rupture")
    receive(order, line, "10", "10", J + timedelta(days=3), storekeeper)
    totals = quality.order_quality(order)["totals"]
    assert (totals["on_time"], totals["late"]) == (D(0), D(10))


def test_reference_date_falls_back(make_order, local, bearing, condition):
    order = make_order(local, [(bearing, 10)])
    line = order.lines.select_related("purchase_order__supplier", "supplier_item").get()
    line.requested_on = J
    assert quality.reference_date(line) == J
    line.requested_on = None
    order.requested_delivery_on = J + timedelta(days=1)
    line.purchase_order = order
    assert quality.reference_date(line) == J + timedelta(days=1)
    order.requested_delivery_on = None
    expected = order.ordered_on + timedelta(days=line.supplier_item.lead_time_days)
    assert quality.reference_date(line) == expected


def period():
    return {"start": TODAY - timedelta(days=365), "end": TODAY}


def test_supplier_on_time_and_conformity_rates(known, local):
    result = quality.supplier_quality(local, **period())
    assert result["received_lines"] == 2
    assert result["on_time_rate"] == pytest.approx(0.5)
    assert result["conformity_rate"] == pytest.approx(12 / 14, abs=1e-4)
    assert result["avg_delay_days"] == pytest.approx(3)
    assert result["open_nonconformities"] == 1


def test_lead_time_deviation(make_order, local, bearing, storekeeper, condition):
    SupplierItem.objects.filter(pk=condition.pk).update(lead_time_days=10)
    sent = TODAY - timedelta(days=20)
    order = make_order(local, [(bearing, 5)], sent=sent)
    receive(order, order.lines.get(), "5", "5", sent + timedelta(days=12), storekeeper)
    result = quality.supplier_quality(local, **period())
    assert result["lead_time_deviation_days"] == pytest.approx(2)
    assert result["lead_time_compliance_rate"] == pytest.approx(0)


def test_price_compliance(make_order, local, bearing, condition):
    PriceHistory.objects.create(
        supplier_item=condition,
        unit_price=D("18.5"),
        currency="TND",
        effective_on=TODAY - timedelta(days=40),
        source="MANUAL",
    )
    make_order(local, [(bearing, 5)], price="20")
    assert quality.supplier_quality(local, **period())["price_compliance_rate"] == 0


def test_price_compliance_without_earlier_price(make_order, local, bearing, condition):
    PriceHistory.objects.filter(supplier_item=condition).delete()
    make_order(local, [(bearing, 5)], price="20")
    assert quality.supplier_quality(local, **period())["price_compliance_rate"] == 1


def test_confirmation_within_two_business_days(make_order, local, bearing, buyer, condition):
    thursday = date(2026, 11, 5)
    quick = make_order(local, [(bearing, 1)], sent=thursday)
    slow = make_order(local, [(bearing, 1)], sent=thursday)
    PurchaseOrder.objects.filter(pk=quick.pk).update(confirmed_at=at(date(2026, 11, 6)))
    PurchaseOrder.objects.filter(pk=slow.pk).update(confirmed_at=at(date(2026, 11, 11)))
    result = quality.supplier_quality(local, start=date(2026, 11, 1), end=date(2026, 11, 30))
    assert result["confirmation_rate"] == pytest.approx(0.5)


def test_period_and_sites_filter(
    known, make_order, local, bearing, other_site, storekeeper, buyer, site
):
    warehouses.save_warehouse(
        Warehouse(site=other_site, code="MAG-SOU", name="Magasin Sousse", is_default=True),
        user=None,
    )
    far = make_order(local, [(bearing, 3)], where=other_site)
    receive(far, far.lines.get(), "3", "3", TODAY - timedelta(days=1), buyer)
    assert quality.supplier_quality(local, **period())["received_lines"] == 3
    assert quality.supplier_quality(local, **period(), site_ids={site.pk})["received_lines"] == 2
    recent = {"start": TODAY - timedelta(days=4), "end": TODAY}
    assert quality.supplier_quality(local, **recent)["received_lines"] == 2
    assert quality.supplier_quality(local, **recent, site_ids={site.pk})["received_lines"] == 1


def test_monthly_series_has_twelve_months(known, local):
    monthly = quality.supplier_quality(local, **period())["monthly"]
    assert len(monthly) == 12
    assert monthly[-1]["month"] == TODAY.strftime("%Y-%m")
    received = sum(row["received_lines"] for row in monthly)
    assert received == 2
    assert all(row["on_time_rate"] is None for row in monthly if row["received_lines"] == 0)


def test_item_purchase_history_lists_orders_newest_first_in_dinars(
    make_order, local, importer, bearing, buyer, site, condition, make_approved
):
    old = make_order(local, [(bearing, 4)], sent=TODAY - timedelta(days=30))
    euro = make_order(
        importer, [(bearing, 2)], sent=TODAY - timedelta(days=10), price="10", rate="3.385"
    )
    draft = make_approved(site, bearing, "7")
    orders.from_request_lines(list(draft.lines.all()), supplier=local, user=buyer)
    history = quality.item_purchase_history(bearing, site_ids=None)
    assert [row["order_code"] for row in history["lines"]] == [euro.code, old.code]
    assert history["lines"][0]["unit_cost_tnd"] == D("33.8500")
    assert history["lines"][0]["on_time"] is None


def test_item_purchase_history_summarises_by_supplier(
    make_order, local, importer, bearing, storekeeper, condition
):
    first = make_order(local, [(bearing, 4)], price="30", sent=TODAY - timedelta(days=30))
    second = make_order(local, [(bearing, 6)], price="35", sent=TODAY - timedelta(days=20))
    receive(first, first.lines.get(), "4", "4", TODAY - timedelta(days=25), storekeeper)
    receive(second, second.lines.get(), "6", "5", TODAY - timedelta(days=15), storekeeper)
    make_order(importer, [(bearing, 1)], price="10", rate="3.385", sent=TODAY - timedelta(days=5))
    history = quality.item_purchase_history(bearing, site_ids=None)
    rows = {row["supplier_name"]: row for row in history["by_supplier"]}
    assert set(rows) == {"Sotu Roulements", "SKF Europe"}
    local_row = rows["Sotu Roulements"]
    assert (local_row["orders"], local_row["quantity_ordered"], local_row["quantity_rejected"]) == (
        2,
        D(10),
        D(1),
    )
    assert local_row["avg_cost_tnd"] == D("33.000")
    assert local_row["conformity_rate"] == pytest.approx(9 / 10)
    only = quality.item_purchase_history(bearing, site_ids=None, supplier=importer)
    assert [row["supplier_name"] for row in only["by_supplier"]] == ["SKF Europe"]


def test_quality_endpoints_need_read_rights(api_client, known, make_member, site, manager, bearing):
    technician = make_member("technician", site)
    urls = [
        f"/api/v1/purchase-orders/{known.pk}/quality/",
        f"/api/v1/companies/{known.supplier_id}/supplier-quality/",
        f"/api/v1/items/{bearing.pk}/purchase-history/",
    ]
    api_client.force_authenticate(technician)
    for url in urls:
        assert api_client.get(url).status_code in (403, 404), url
    api_client.force_authenticate(manager)
    body = api_client.get(urls[0]).json()
    assert body["totals"]["rejected"] == "2.000"
    assert api_client.get(urls[1]).json()["received_lines"] == 2
    history = api_client.get(urls[2]).json()
    assert history["count"] == 1 and history["by_supplier"][0]["orders"] == 1
