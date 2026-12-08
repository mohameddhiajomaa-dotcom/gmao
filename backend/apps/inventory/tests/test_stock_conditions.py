"""Filtre sur mesure et synthèse de la liste du stock (bloc 5.1, E64)."""

import json
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.services import replenishment, stock

pytestmark = pytest.mark.django_db
URL = "/api/v1/stock/"


def where(*rules, op="and"):
    return json.dumps({"op": op, "rules": list(rules)})


@pytest.fixture
def lines(bearing, grease, store, admin):
    stock.receive(bearing, store, Decimal(2), Decimal("6"), user=None)
    far = timezone.localdate() + timedelta(days=200)
    stock.receive(
        grease, store, Decimal(50), Decimal("3"), user=None, lot_number="L-0", expires_on=far
    )
    low = stock.line_for(bearing, store)
    policy = replenishment.recompute(low)
    replenishment.force(
        policy, user=admin, safety_stock=Decimal(5), reorder_point=Decimal(8), max_qty=Decimal(20)
    )
    return low, stock.line_for(grease, store)


def codes(response):
    assert response.status_code == 200, response.content
    return sorted(row["item_code"] for row in response.json()["results"])


def test_alert_safety_keeps_lines_below_safety_stock(api_client, admin, lines, bearing, site):
    api_client.force_authenticate(admin)
    rule = {"field": "alert", "operator": "in", "value": ["safety"]}
    response = api_client.get(URL, {"where": where(rule), "site": str(site.pk)})
    assert codes(response) == [bearing.code]


def test_supply_policy_and_warehouse_rules(api_client, admin, lines, store, site):
    api_client.force_authenticate(admin)
    rules = [
        {"field": "warehouse", "operator": "in", "value": [str(store.pk)]},
        {"field": "in_stock", "operator": "is_true"},
    ]
    response = api_client.get(URL, {"where": where(*rules), "site": str(site.pk)})
    assert len(codes(response)) == 2
    rule = {"field": "supply_policy", "operator": "in", "value": ["JUST_IN_TIME"]}
    assert codes(api_client.get(URL, {"where": where(rule), "site": str(site.pk)})) == []
    # Sans politique choisie ni proposée, un article stocké est en « point de commande ».
    rule["value"] = ["REORDER_POINT"]
    assert len(codes(api_client.get(URL, {"where": where(rule), "site": str(site.pk)}))) == 2


def test_expiring_rule(api_client, admin, lines, grease, site):
    _low, line = lines
    soon = timezone.localdate() + timedelta(days=10)
    stock.receive(
        grease,
        line.warehouse,
        Decimal(5),
        Decimal("3"),
        user=None,
        lot_number="L-1",
        expires_on=soon,
    )
    api_client.force_authenticate(admin)
    rule = {"field": "expiring", "operator": "is_true"}
    assert codes(api_client.get(URL, {"where": where(rule), "site": str(site.pk)})) == [grease.code]


def test_summary_counts_value_and_alerts(api_client, admin, lines, site):
    api_client.force_authenticate(admin)
    response = api_client.get(URL + "summary/", {"site": str(site.pk)})
    assert response.status_code == 200, response.content
    body = response.json()
    assert body["below_safety"] == 1
    assert body["below_reorder"] == 1
    assert body["expiring"] == 0
    assert Decimal(body["value"]) == Decimal("162.000")


def test_schema_is_readable_by_a_storekeeper(api_client, make_member, site):
    api_client.force_authenticate(make_member("storekeeper", site))
    response = api_client.get("/api/v1/filters/stock/schema/")
    assert response.status_code == 200
    keys = {row["key"] for row in response.json()["fields"]}
    assert {"warehouse", "category", "alert", "supply_policy", "expiring"} <= keys
