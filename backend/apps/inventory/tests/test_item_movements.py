"""Synthèse des mouvements d'une pièce (bloc 5.2, E65) : totaux et courbe du solde par magasin."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.services import stock

pytestmark = pytest.mark.django_db
URL = "/api/v1/stock-movements/item-summary/"


def test_totals_and_series_per_warehouse(api_client, admin, bearing, store, annex, cost_center):
    stock.receive(bearing, store, Decimal(10), Decimal("6"), user=None)
    stock.receive(bearing, annex, Decimal(4), Decimal("6"), user=None)
    stock.issue(bearing, store, Decimal(3), user=None, cost_center=cost_center)
    line = stock.line_for(bearing, store)
    stock.adjust(bearing, store, Decimal(-1), user=None, comment="Inventaire")
    api_client.force_authenticate(admin)
    response = api_client.get(URL, {"item": str(bearing.pk)})
    assert response.status_code == 200, response.content
    body = response.json()
    assert Decimal(body["totals"]["entries"]) == Decimal(14)
    assert Decimal(body["totals"]["exits"]) == Decimal(3)
    assert Decimal(body["totals"]["adjustments"]) == Decimal(-1)
    series = {row["warehouse_code"]: row["points"] for row in body["series"]}
    assert [Decimal(point["qty_after"]) for point in series[store.code]] == [
        Decimal(10),
        Decimal(7),
        Decimal(6),
    ]
    assert [Decimal(point["qty_after"]) for point in series[annex.code]] == [Decimal(4)]
    assert line.warehouse_id == store.pk


def test_period_and_no_movement(api_client, admin, bearing, store):
    api_client.force_authenticate(admin)
    empty = api_client.get(URL, {"item": str(bearing.pk)}).json()
    assert empty["series"] == []
    assert Decimal(empty["totals"]["entries"]) == 0
    old = timezone.now() - timedelta(days=100)
    stock.receive(bearing, store, Decimal(5), Decimal("6"), user=None, performed_at=old)
    stock.receive(bearing, store, Decimal(2), Decimal("6"), user=None)
    since = (timezone.localdate() - timedelta(days=30)).isoformat()
    body = api_client.get(URL, {"item": str(bearing.pk), "date_from": since}).json()
    assert Decimal(body["totals"]["entries"]) == Decimal(2)
    assert [Decimal(p["qty_after"]) for p in body["series"][0]["points"]] == [Decimal(7)]


def test_item_is_required(api_client, admin):
    api_client.force_authenticate(admin)
    assert api_client.get(URL).status_code == 400
