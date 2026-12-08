"""Contenu d'un emplacement de magasin (bloc 5.2, E65)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.models import Bin, ItemStock
from apps.inventory.services import stock, warehouses

pytestmark = pytest.mark.django_db


@pytest.fixture
def bins(store):
    first = warehouses.save_bin(Bin(warehouse=store, aisle="A", rack="01", level="01"), user=None)
    empty = warehouses.save_bin(Bin(warehouse=store, aisle="A", rack="01", level="02"), user=None)
    return first, empty


def url(store, row, suffix=""):
    return f"/api/v1/warehouses/{store.pk}/bins/{row.pk}/{suffix}"


def test_contents_lists_items_stored_in_the_bin(api_client, admin, store, bins, bearing, grease):
    first, empty = bins
    stock.receive(bearing, store, Decimal(8), Decimal("6"), user=None)
    expires = timezone.localdate() + timedelta(days=90)
    stock.receive(
        grease, store, Decimal(3), Decimal("4"), user=None, lot_number="L-9", expires_on=expires
    )
    ItemStock.objects.filter(warehouse=store).update(default_bin=first)
    api_client.force_authenticate(admin)
    response = api_client.get(url(store, first, "contents/"))
    assert response.status_code == 200, response.content
    rows = {row["item_code"]: row for row in response.json()}
    assert Decimal(rows[bearing.code]["qty_on_hand"]) == Decimal(8)
    assert rows[grease.code]["lots"][0]["number"] == "L-9"
    assert api_client.get(url(store, empty, "contents/")).json() == []
    page = api_client.get(f"/api/v1/warehouses/{store.pk}/bins/").json()["results"]
    listed = {row["code"]: row["items_count"] for row in page}
    assert listed == {first.code: 2, empty.code: 0}


def test_contents_hidden_without_stock_rights(api_client, make_member, store, bins, site):
    first, _empty = bins
    user = make_member("requester", site)  # ni magasin ni stock
    api_client.force_authenticate(user)
    response = api_client.get(url(store, first, "contents/"))
    assert response.status_code == 404
