"""Widgets d'accueil du stock et des achats (lot 12.2)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.widgets import ROLE_DEFAULTS
from apps.inventory.models import ReplenishmentPolicy, Warehouse
from apps.inventory.services import counts, replenishment, stock, warehouses

pytestmark = pytest.mark.django_db
D = Decimal
URL = "/api/v1/dashboard/widgets/"
TODAY = timezone.localdate()


def widget(api_client, user, code):
    api_client.force_authenticate(user)
    response = api_client.get(f"{URL}{code}/")
    assert response.status_code == 200, response.data
    return response.json()


def codes(body):
    return [item["code"] for item in body["items"]]


def values(body):
    return {row["key"]: row["value"] for row in body["values"]}


def thresholds(item, store, admin, quantity, **values):
    if quantity:
        stock.receive(item, store, D(quantity), D(10), user=None)
    line = stock.line_for(item, store)
    policy, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
    replenishment.force(policy, user=admin, **values)
    return line


@pytest.fixture
def other_store(other_site):
    return warehouses.save_warehouse(
        Warehouse(site=other_site, code="MAG-SOU", name="Magasin Sousse", is_default=True),
        user=None,
    )


# Magasinier


@pytest.fixture
def stock_lines(make_item, store, other_store, admin):
    """Une pièce vitale sous son stock de sécurité, deux lignes sous le point de commande, une
    ligne au-dessus de ses seuils, une ligne sous le seuil sur l'autre site."""
    vital = make_item("Capteur de niveau", criticality="VITAL")
    thresholds(vital, store, admin, 1, safety_stock=D(3), reorder_point=D(5), max_qty=D(10))
    belt = make_item("Courroie")
    thresholds(belt, store, admin, 4, safety_stock=D(1), reorder_point=D(6), max_qty=D(20))
    seal = make_item("Joint")
    thresholds(seal, store, admin, 2, safety_stock=D(0), reorder_point=D(3), max_qty=D(10))
    fine = make_item("Graisse")
    thresholds(fine, store, admin, 30, safety_stock=D(2), reorder_point=D(5), max_qty=D(40))
    far = make_item("Filtre Sousse")
    thresholds(far, other_store, admin, 1, safety_stock=D(0), reorder_point=D(5), max_qty=D(9))
    return {"vital": vital, "belt": belt, "seal": seal, "fine": fine, "far": far}


def test_stock_alerts_lists_safety_first_then_reorder_point(api_client, storekeeper, stock_lines):
    body = widget(api_client, storekeeper, "stock_alerts")
    assert codes(body) == [stock_lines[name].code for name in ("vital", "belt", "seal")]
    first = body["items"][0]
    assert (first["kind"], first["id"], first["state"], first["color"]) == (
        "spare_part",
        str(stock_lines["vital"].pk),
        "SAFETY",
        "red",
    )
    assert body["items"][1]["state"] == "REORDER"
    assert body["total"] == 3
    assert values(body) == {"below_safety_stock": 1, "below_reorder_point": 3}


def test_stock_alerts_is_limited_to_readable_sites(
    api_client, make_member, other_site, stock_lines
):
    body = widget(api_client, make_member("storekeeper", other_site), "stock_alerts")
    assert codes(body) == [stock_lines["far"].code]


@pytest.fixture
def expected(make_order, local, bearing, seal_item, make_item, condition):
    """Lignes attendues à J+3, en retard (J−2), à J+10 ; une ligne soldée."""
    from apps.purchasing.models import PurchaseOrderLine

    soon = make_order(local, [(bearing, 5)])
    late = make_order(local, [(seal_item, 4)])
    far = make_order(local, [(make_item("Poulie"), 2)])
    done = make_order(local, [(make_item("Clavette"), 1)])
    for order, day in ((soon, 3), (late, -2), (far, 10), (done, 1)):
        PurchaseOrderLine.objects.filter(purchase_order=order).update(
            expected_on=TODAY + timedelta(days=day), promised_on=TODAY + timedelta(days=day)
        )
    PurchaseOrderLine.objects.filter(purchase_order=done).update(quantity_received=D(1))
    return {"soon": soon, "late": late, "far": far, "done": done}


@pytest.fixture
def seal_item(make_item):
    return make_item("Joint torique 40x3", "4.000")


@pytest.fixture
def make_order(make_approved, site, buyer, store):
    from apps.purchasing.services import orders

    def make(supplier, lines, *, where=None):
        requests = [make_approved(where or site, item, str(qty)) for item, qty in lines]
        request_lines = [line for request in requests for line in request.lines.all()]
        order = orders.from_request_lines(request_lines, supplier=supplier, user=buyer)
        return orders.send(order, user=buyer, notify_supplier=False)

    return make


def test_expected_receipts_within_seven_days_or_late(api_client, storekeeper, expected):
    body = widget(api_client, storekeeper, "expected_receipts")
    assert codes(body) == [expected["late"].code, expected["soon"].code]
    late, soon = body["items"]
    assert (late["kind"], late["id"], late["overdue"]) == (
        "purchase_order",
        str(expected["late"].pk),
        True,
    )
    assert soon["overdue"] is False
    assert values(body) == {"late": 1, "this_week": 1}


def test_expected_receipts_is_limited_to_readable_sites(
    api_client, make_member, other_site, expected
):
    body = widget(api_client, make_member("storekeeper", other_site), "expected_receipts")
    assert body["total"] == 0 and body["items"] == []


@pytest.fixture
def open_counts(store, other_store, admin, make_item):
    stock.receive(make_item("Vis"), store, D(5), D(1), user=None)
    stock.receive(make_item("Écrou"), other_store, D(5), D(1), user=None)
    here = counts.create_count(store, user=admin, mode="CYCLE", planned_on=TODAY)
    there = counts.create_count(other_store, user=admin, mode="CYCLE", planned_on=TODAY)
    return here, there


def test_counts_to_do_lists_open_counts_and_due_lines(api_client, storekeeper, open_counts, store):
    here, _there = open_counts
    body = widget(api_client, storekeeper, "counts_to_do")
    assert codes(body) == [here.code]
    assert body["items"][0]["kind"] == "stock_count"
    assert values(body) == {"due_lines": len(counts.due_lines(store))}


def test_counts_to_do_is_limited_to_readable_sites(
    api_client, make_member, other_site, open_counts
):
    _here, there = open_counts
    body = widget(api_client, make_member("storekeeper", other_site), "counts_to_do")
    assert codes(body) == [there.code]


def test_storekeeper_default_layout():
    assert ROLE_DEFAULTS["storekeeper"] == [
        "stock_alerts",
        "parts_to_prepare",
        "expected_receipts",
        "counts_to_do",
        "rotable_repairs",  # lot 20.2
    ]


def test_empty_organisation_gives_zero_totals(api_client, storekeeper):
    for code in ("stock_alerts", "expected_receipts", "counts_to_do"):
        body = widget(api_client, storekeeper, code)
        assert body["total"] == 0 and body["items"] == []


# Acheteur, responsable maintenance, direction


def _request(user, site, item, *, quantity="2", price="20", **fields):
    from apps.purchasing.models import PurchaseRequest
    from apps.purchasing.services import requests as pr_services

    request = pr_services.create_request(
        user=user,
        site=site,
        lines=[{"item": item, "quantity": D(quantity), "estimated_unit_price": D(price)}],
    )
    if fields:
        PurchaseRequest.objects.filter(pk=request.pk).update(**fields)
        request.refresh_from_db()
    return request


def test_requests_to_process_shows_automatic_drafts_and_approved_without_order(
    api_client, buyer, leader, site, bearing, make_approved, order
):
    _request(leader, site, bearing)  # brouillon manuel : absent
    reorder = _request(leader, site, bearing, origin="REORDER")
    urgent = _request(leader, site, bearing, origin="SAFETY_STOCK", priority="URGENT")
    approved = make_approved(site, bearing)
    body = widget(api_client, buyer, "purchase_requests_to_process")
    assert codes(body) == [urgent.code, reorder.code, approved.code]
    assert body["items"][0]["kind"] == "purchase_request"
    assert values(body) == {"auto_drafts": 2, "approved_to_order": 1}


def test_requests_to_process_is_limited_to_readable_sites(
    api_client, make_member, other_site, leader, site, bearing
):
    _request(leader, site, bearing, origin="REORDER")
    body = widget(api_client, make_member("buyer", other_site), "purchase_requests_to_process")
    assert body["total"] == 0


def test_request_approvals_only_at_my_level(api_client, manager, leader, site, bearing):
    mine = _request(leader, site, bearing, status="SUBMITTED", current_level=1)
    _request(leader, site, bearing, quantity="400", status="SUBMITTED", current_level=2)
    body = widget(api_client, manager, "purchase_request_approvals")
    assert codes(body) == [mine.code]


def test_request_approvals_is_limited_to_readable_sites(
    api_client, make_member, other_site, leader, site, bearing
):
    _request(leader, site, bearing, status="SUBMITTED", current_level=1)
    other = make_member("maintenance_manager", other_site)
    assert widget(api_client, other, "purchase_request_approvals")["total"] == 0


@pytest.fixture
def tracked(make_order, local, bearing, seal_item, make_item, condition):
    """Une ligne en retard (promise à J−3), une à risque (besoin J+2, arrivée J+5), une à
    l'heure."""
    from apps.purchasing.models import PurchaseOrderLine

    late = make_order(local, [(bearing, 5)])
    risky = make_order(local, [(seal_item, 4)])
    fine = make_order(local, [(make_item("Poulie"), 2)])
    day = lambda n: TODAY + timedelta(days=n)  # noqa: E731
    PurchaseOrderLine.objects.filter(purchase_order=late).update(
        promised_on=day(-3), expected_on=day(-3)
    )
    PurchaseOrderLine.objects.filter(purchase_order=risky).update(
        promised_on=day(5), expected_on=day(5), requested_on=day(2)
    )
    PurchaseOrderLine.objects.filter(purchase_order=fine).update(
        promised_on=day(5), expected_on=day(5), requested_on=day(9)
    )
    return {"late": late, "risky": risky, "fine": fine}


def test_late_orders_late_then_at_risk(api_client, buyer, tracked):
    body = widget(api_client, buyer, "late_orders")
    assert codes(body) == [tracked["late"].code, tracked["risky"].code]
    assert body["items"][0]["overdue"] is True and body["items"][0]["kind"] == "purchase_order"
    assert values(body) == {"late": 1, "at_risk": 1}


def test_late_orders_is_limited_to_readable_sites(api_client, make_member, other_site, tracked):
    assert widget(api_client, make_member("buyer", other_site), "late_orders")["total"] == 0


def test_supply_risks_widget_counts(api_client, buyer, make_item, local, condition):
    from apps.purchasing.models import SupplierItem
    from apps.purchasing.services import conditions

    pump = make_item("Pompe doseuse", criticality="VITAL")
    conditions.save_supplier_item(
        SupplierItem(item=pump, supplier=local, unit_price=D("10"), preference_rank=1), user=None
    )
    make_item("Capteur vital", criticality="VITAL")  # sans fournisseur agréé
    body = widget(api_client, buyer, "supply_risks")
    assert codes(body)[0] == pump.code
    assert body["items"][0]["kind"] == "spare_part"
    assert values(body) == {"single_source": 1, "no_approved_supplier": 1, "long_lead_time": 0}


def test_supply_risks_widget_is_limited_to_readable_sites(
    api_client, make_member, other_site, make_item, store, other_store, local
):
    from apps.purchasing.models import SupplierItem
    from apps.purchasing.services import conditions

    pump = make_item("Pompe doseuse", criticality="VITAL")
    conditions.save_supplier_item(
        SupplierItem(item=pump, supplier=local, unit_price=D("10"), preference_rank=1), user=None
    )
    stock.receive(pump, store, D(1), D(10), user=None)
    stock.receive(make_item("Autre"), other_store, D(1), D(10), user=None)
    body = widget(api_client, make_member("buyer", other_site), "supply_risks")
    assert pump.code not in codes(body)


def test_supplier_on_time_rates_and_empty_period_is_null(
    api_client, make_member, site, other_site, sent_order, storekeeper
):
    from apps.purchasing.services import receipts

    direction = make_member("management")
    body = widget(api_client, direction, "supplier_on_time")
    assert values(body)["on_time_rate"] is None and body["total"] == 0
    line = sent_order.lines.get()
    receipts.receive(
        sent_order,
        user=storekeeper,
        lines=[
            {
                "line": line,
                "quantity_received": D(10),
                "quantity_accepted": D(8),
                "nc_type": "QUALITY",
                "nc_description": "Défaut",
            }
        ],
    )
    body = widget(api_client, direction, "supplier_on_time")
    assert values(body)["conformity_rate"] == 0.8
    assert values(body)["received_lines"] == 1
    assert body["total"] == 1
    other = make_member("management", other_site)
    assert widget(api_client, other, "supplier_on_time")["total"] == 0


def test_buyer_manager_and_management_default_layouts():
    assert ROLE_DEFAULTS["buyer"] == [
        "purchase_requests_to_process",
        "rfqs_in_progress",  # lot 21.1
        "late_orders",
        "supply_risks",
    ]
    manager = ROLE_DEFAULTS["maintenance_manager"]
    assert manager[manager.index("pending_approvals") + 1] == "purchase_request_approvals"
    assert ROLE_DEFAULTS["management"][-4:] == [
        "supplier_on_time",
        "supply_risks",
        "open_incidents",  # lot 26.4
        "machine_health",  # lot 28
    ]


def test_supply_widgets_query_count(api_client, buyer, storekeeper, make_order, local, make_item):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from apps.purchasing.models import PurchaseOrderLine

    def add(count):
        for index in range(count):
            order = make_order(local, [(make_item(f"Pièce {index}-{count}"), 2)])
            PurchaseOrderLine.objects.filter(purchase_order=order).update(
                promised_on=TODAY - timedelta(days=1), expected_on=TODAY - timedelta(days=1)
            )

    def queries(user, code):
        api_client.force_authenticate(user)
        with CaptureQueriesContext(connection) as captured:
            assert api_client.get(f"{URL}{code}/").status_code == 200
        return len(captured.captured_queries)

    add(3)
    few = {code: queries(buyer, code) for code in ("late_orders",)}
    few["expected_receipts"] = queries(storekeeper, "expected_receipts")
    add(12)
    assert queries(buyer, "late_orders") <= few["late_orders"] + 2
    assert queries(storekeeper, "expected_receipts") <= few["expected_receipts"] + 2
