"""Classement des fournisseurs par article et classement global (lot 10.2, tâche 3)."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Company
from apps.purchasing.models import PurchaseOrder, SupplierItem
from apps.purchasing.services import ahp, conditions, orders, ranking, receipts

pytestmark = pytest.mark.django_db
D = Decimal
TODAY = timezone.localdate()
WEIGHTS = {
    "PRICE:LEAD_TIME": 2,
    "PRICE:ON_TIME": 4,
    "PRICE:CONFORMITY": 4,
    "LEAD_TIME:ON_TIME": 2,
    "LEAD_TIME:CONFORMITY": 2,
    "ON_TIME:CONFORMITY": 1,
}


def at(day: date):
    return timezone.make_aware(datetime.combine(day, time(10)))


@pytest.fixture(autouse=True)
def weights(org, buyer):
    ahp.save(org, WEIGHTS, user=buyer)


@pytest.fixture
def comptoir(make_supplier):
    return make_supplier("COMPTOIR", "Comptoir du Roulement", email="ventes@comptoir.tn")


def offer(item, supplier, price, lead, rank, **fields):
    return conditions.save_supplier_item(
        SupplierItem(
            item=item,
            supplier=supplier,
            unit_price=D(price),
            lead_time_days=lead,
            preference_rank=rank,
            **fields,
        ),
        user=None,
    )


def row_of(result, supplier):
    return next(row for row in result["rows"] if row["supplier"] == supplier.pk)


@pytest.fixture
def known(bearing, local, comptoir):
    a = offer(bearing, local, "100", 10, 1)
    b = offer(bearing, comptoir, "80", 20, 2)
    return a, b


def test_weighted_sum_on_a_known_case(bearing, local, comptoir, known):
    given = {
        local.pk: {"on_time_rate": 0.9, "conformity_rate": 1.0, "received_lines": 9},
        comptoir.pk: {"on_time_rate": 1.0, "conformity_rate": 0.95, "received_lines": 9},
    }
    result = ranking.rank_item(bearing, rates=given)
    a, b = row_of(result, local), row_of(result, comptoir)
    assert a["scores"] == pytest.approx(
        {"PRICE": 0.8, "LEAD_TIME": 1, "ON_TIME": 0.9, "CONFORMITY": 1}
    )
    assert b["scores"] == pytest.approx(
        {"PRICE": 1, "LEAD_TIME": 0.5, "ON_TIME": 1, "CONFORMITY": 0.95}
    )
    assert (a["total"], b["total"]) == (pytest.approx(0.8875), pytest.approx(0.86875))
    assert (a["rank"], b["rank"], a["is_main"]) == (1, 2, True)
    assert result["weights"]["PRICE"] == pytest.approx(0.5)


@pytest.fixture
def euro_order(make_approved, site, bearing, importer, buyer, store):
    def make(rate):
        request = make_approved(site, bearing, "1")
        order = orders.from_request_lines(list(request.lines.all()), supplier=importer, user=buyer)
        line = order.lines.get()
        line.unit_price = D("100")  # au prix de la condition : l'envoi ne la modifie pas
        orders.save_line(line, user=buyer)
        order.exchange_rate = D(rate)
        order.save(update_fields=["exchange_rate"])
        return orders.send(order, user=buyer, notify_supplier=False)

    return make


def test_euro_price_uses_the_last_order_rate(bearing, local, importer, euro_order, org):
    offer(bearing, local, "300", 10, 1)
    offer(bearing, importer, "100", 10, 2)
    old = euro_order("3.3")
    PurchaseOrder.objects.filter(pk=old.pk).update(sent_at=at(TODAY - timedelta(days=30)))
    euro_order("3.4")
    assert ranking.exchange_rate(org, "EUR") == D("3.4")
    assert row_of(ranking.rank_item(bearing), importer)["price_tnd"] == D("340.000")


def test_euro_price_without_rate_is_unknown_and_estimated(bearing, local, importer):
    offer(bearing, local, "300", 10, 1)
    offer(bearing, importer, "100", 10, 2)
    row = row_of(ranking.rank_item(bearing), importer)
    assert row["price_tnd"] is None
    assert "PRICE" in row["estimated"]
    assert row["scores"]["PRICE"] == pytest.approx(1)  # moyenne des notes connues (seul : 1)


def test_supplier_without_history_gets_the_average_and_a_badge(bearing, local, comptoir, known):
    result = ranking.rank_item(
        bearing,
        rates={local.pk: {"on_time_rate": 0.8, "conformity_rate": 0.9, "received_lines": 5}},
    )
    b = row_of(result, comptoir)
    assert b["no_history"] is True
    assert set(b["estimated"]) == {"ON_TIME", "CONFORMITY"}
    assert b["scores"]["ON_TIME"] == pytest.approx(1)  # 0,8 / 0,8 : la seule note connue
    assert row_of(result, local)["no_history"] is False


@pytest.fixture
def received_after(make_approved, site, bearing, local, buyer, storekeeper, store):
    def make(days):
        request = make_approved(site, bearing, "2")
        order = orders.from_request_lines(list(request.lines.all()), supplier=local, user=buyer)
        order = orders.send(order, user=buyer, notify_supplier=False)
        sent = TODAY - timedelta(days=days + 5)
        PurchaseOrder.objects.filter(pk=order.pk).update(sent_at=at(sent), ordered_on=sent)
        order.refresh_from_db()
        line = order.lines.get()
        receipts.receive(
            order,
            user=storekeeper,
            lines=[{"line": line, "quantity_received": D(2), "quantity_accepted": D(2)}],
            received_at=at(sent + timedelta(days=days)),
        )
        return order

    return make


def test_real_lead_time_beats_announced(bearing, local, comptoir, known, received_after):
    received_after(7)
    row = row_of(ranking.rank_item(bearing), local)
    assert (row["lead_time_days"], row["lead_time_source"]) == (7, "REAL")
    assert row["no_history"] is False


def test_announced_lead_time_when_never_received(bearing, local, comptoir, known):
    row = row_of(ranking.rank_item(bearing), comptoir)
    assert (row["lead_time_days"], row["lead_time_source"]) == (20, "ANNOUNCED")


def test_blocked_supplier_and_inactive_condition_are_not_ranked(
    bearing, local, comptoir, make_supplier, known
):
    blocked = make_supplier("BLOQUE", "Fournisseur bloqué", status="BLOCKED", email="x@y.tn")
    offer(bearing, blocked, "50", 5, 3)
    SupplierItem.objects.filter(supplier=comptoir).update(is_active=False)
    result = ranking.rank_item(bearing)
    assert [row["supplier"] for row in result["rows"]] == [local.pk]


def test_single_supplier_is_ranked_first(bearing, local):
    offer(bearing, local, "100", 10, 1)
    [row] = ranking.rank_item(bearing)["rows"]
    assert (row["rank"], row["total"]) == (1, pytest.approx(1))


def test_ties_break_on_preference(bearing, local, comptoir):
    offer(bearing, local, "100", 10, 2)
    offer(bearing, comptoir, "100", 10, 1)
    rows = ranking.rank_item(bearing)["rows"]
    assert rows[0]["total"] == pytest.approx(rows[1]["total"])
    assert [row["supplier"] for row in rows] == [comptoir.pk, local.pk]


def test_rankings_list_flags_main_is_not_best(api_client, buyer, bearing, local, comptoir):
    offer(bearing, local, "100", 10, 2)  # meilleur : délai court
    offer(bearing, comptoir, "80", 20, 1)  # principal
    api_client.force_authenticate(buyer)
    rows = api_client.get("/api/v1/supplier-rankings/?mismatch=true").json()["results"]
    assert [row["item_code"] for row in rows] == [bearing.code]
    assert rows[0]["main_supplier_name"] == "Comptoir du Roulement"
    assert rows[0]["best_supplier_name"] == "Sotu Roulements"
    assert rows[0]["main_is_best"] is False
    detail = api_client.get(f"/api/v1/items/{bearing.pk}/supplier-ranking/").json()
    assert detail["rows"][0]["supplier_name"] == "Sotu Roulements"


def test_global_evaluation_ranks_suppliers_with_rates(api_client, buyer, local, received_after):
    received_after(3)
    api_client.force_authenticate(buyer)
    rows = api_client.get("/api/v1/supplier-evaluation/").json()
    assert [row["supplier_name"] for row in rows] == ["Sotu Roulements"]
    assert rows[0]["rank"] == 1 and rows[0]["received_lines"] == 1
    assert set(rows[0]["scores"]) == {"PRICE", "LEAD_TIME", "ON_TIME", "CONFORMITY"}


def test_make_main_sets_rank_one(api_client, buyer, bearing, local, comptoir, known):
    a, b = known
    api_client.force_authenticate(buyer)
    response = api_client.post(f"/api/v1/supplier-items/{b.pk}/make-main/")
    assert response.status_code == 200, response.json()
    a.refresh_from_db()
    b.refresh_from_db()
    assert (b.preference_rank, a.preference_rank) == (1, 2)


def test_make_main_on_blocked_supplier_is_refused(bearing, local, comptoir, known, buyer):
    a, b = known
    Company.objects.filter(pk=comptoir.pk).update(status="BLOCKED")
    b.refresh_from_db()
    with pytest.raises(BusinessRuleError):
        ranking.make_main(b, user=buyer)


def test_storekeeper_cannot_make_main(api_client, storekeeper, known):
    _a, b = known
    api_client.force_authenticate(storekeeper)
    assert api_client.post(f"/api/v1/supplier-items/{b.pk}/make-main/").status_code == 403


def test_audit_74_ranking_items_costs_a_constant_number_of_queries(org, local, comptoir, make_item):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from apps.inventory.models import Item

    def ranked(count):
        for index in range(count):
            item = make_item(f"Joint {Item.objects.count()} {index}", "1.000")
            offer(item, local, "10", 5, 1)
            offer(item, comptoir, "9", 7, 2, currency="EUR")
        with CaptureQueriesContext(connection) as context:
            rows = ranking.rank_items(org, Item.objects.filter(organisation=org))
        return len(context.captured_queries), len(rows)

    few, _rows = ranked(2)
    many, rows = ranked(6)
    assert rows == 8
    assert many - few <= 2, (few, many)
