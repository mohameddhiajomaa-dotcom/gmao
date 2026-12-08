"""API des seuils de réapprovisionnement (lot 11.3, tâche 2)."""

from decimal import Decimal

import pytest

from apps.inventory.models import ItemStock, ReplenishmentPolicy
from apps.inventory.services import replenishment, stock

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def storekeeper(make_member, site):
    return make_member("storekeeper", site)


@pytest.fixture
def technician(make_member, site):
    return make_member("technician", site)


@pytest.fixture
def line(bearing, store):
    stock.receive(bearing, store, D(10), D(5), user=None)
    return stock.line_for(bearing, store)


def _url(line, suffix=""):
    return f"/api/v1/stock/{line.pk}/replenishment/{suffix}"


def test_storekeeper_applies_and_forces(api_client, storekeeper, line):
    api_client.force_authenticate(storekeeper)
    response = api_client.get(_url(line))
    assert response.status_code == 200, response.data
    assert response.data["policy"] == "REORDER_POINT"
    assert response.data["applied"]["reorder_point"] is None
    response = api_client.post(_url(line, "recompute/"))
    assert response.status_code == 200, response.data
    proposal = response.data["proposal"]
    assert "z = " in proposal["explanation"]
    response = api_client.post(_url(line, "apply/"))
    assert response.status_code == 200, response.data
    assert response.data["applied"]["reorder_point"] == f"{proposal['reorder_point']:.3f}"
    assert response.data["is_manual"] is False
    response = api_client.patch(
        _url(line), {"safety_stock": "2", "reorder_point": "6", "max_qty": "20"}, format="json"
    )
    assert response.status_code == 200, response.data
    assert response.data["is_manual"] is True
    assert response.data["applied"]["reorder_point"] == "6.000"
    response = api_client.patch(
        _url(line), {"safety_stock": "8", "reorder_point": "6"}, format="json"
    )
    assert response.status_code == 400
    assert "reorder_point" in response.data["errors"]


def test_technician_reads_only(api_client, technician, line):
    api_client.force_authenticate(technician)
    assert api_client.get(_url(line)).status_code == 200
    assert api_client.post(_url(line, "recompute/")).status_code == 403
    assert api_client.post(_url(line, "apply/")).status_code == 403
    assert api_client.patch(_url(line), {"safety_stock": "1"}, format="json").status_code == 403


def test_stock_list_flags_lines_below_thresholds(api_client, storekeeper, line, admin):
    policy = replenishment.recompute(line)
    replenishment.force(policy, user=admin, safety_stock=D(12), reorder_point=D(15), max_qty=D(40))
    api_client.force_authenticate(storekeeper)
    [row] = api_client.get("/api/v1/stock/").data["results"]
    assert row["supply_policy"] == "REORDER_POINT"
    assert (row["reorder_point"], row["safety_stock"]) == ("15.000", "12.000")
    assert row["below_reorder_point"] is True and row["below_safety_stock"] is True
    assert api_client.get("/api/v1/stock/", {"below_safety_stock": "true"}).data["count"] == 1
    replenishment.force(policy, user=admin, safety_stock=D(2), reorder_point=D(15), max_qty=D(40))
    [row] = api_client.get("/api/v1/stock/").data["results"]
    assert row["below_reorder_point"] is True and row["below_safety_stock"] is False
    assert api_client.get("/api/v1/stock/", {"below_safety_stock": "true"}).data["count"] == 0
    assert api_client.get("/api/v1/stock/", {"below_reorder_point": "true"}).data["count"] == 1
    assert api_client.get("/api/v1/stock/", {"supply_policy": "CALENDAR"}).data["count"] == 0
    assert api_client.get("/api/v1/stock/", {"supply_policy": "REORDER_POINT"}).data["count"] == 1
    # Point 6 : « sous le point de commande » compte l'en-commande, comme la règle 9.
    ItemStock.objects.filter(pk=line.pk).update(qty_on_order=D(6))
    [row] = api_client.get("/api/v1/stock/").data["results"]
    assert row["below_reorder_point"] is False
    assert api_client.get("/api/v1/stock/", {"below_reorder_point": "true"}).data["count"] == 0
    assert ReplenishmentPolicy.objects.count() == 1


SETTINGS = "/api/v1/replenishment/settings/"


def test_replenishment_settings(api_client, admin, storekeeper):
    """Défaut laissé de côté (corrigé le 2026-11-16) : écran des paramètres."""
    api_client.force_authenticate(storekeeper)
    data = api_client.get(SETTINGS).data
    assert data["default_lead_days"] == {"VITAL": 30, "IMPORTANT": 21, "STANDARD": 14}
    assert data["can_change"] is False
    assert api_client.put(SETTINGS, data, format="json").status_code == 403
    api_client.force_authenticate(admin)
    data = {**api_client.get(SETTINGS).data, "ordering_cost": 80, "jit_margin_days": 3}
    data["service_levels"] = {**data["service_levels"], "VITAL": 0.995}
    response = api_client.put(SETTINGS, data, format="json")
    assert response.status_code == 200, response.data
    assert (
        response.data["ordering_cost"] == 80 and response.data["service_levels"]["VITAL"] == 0.995
    )
    bad = {**data, "service_levels": {**data["service_levels"], "STANDARD": 1.2}}
    assert api_client.put(SETTINGS, bad, format="json").status_code == 400
