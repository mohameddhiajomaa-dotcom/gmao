from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.tests.factories import SiteFactory
from apps.inventory.models import Bin
from apps.inventory.services import references, stock, warehouses

pytestmark = pytest.mark.django_db


@pytest.fixture
def storekeeper(make_member, site):
    return make_member("storekeeper", site)


@pytest.fixture
def shelf(store):
    return warehouses.save_bin(Bin(warehouse=store, aisle="A", rack="01", level="01"), user=None)


def scan(api_client, user, code):
    api_client.force_authenticate(user)
    return api_client.get("/api/v1/scan/", {"code": code})


def test_bin_labels(api_client, storekeeper, shelf):
    api_client.force_authenticate(storekeeper)
    response = api_client.post("/api/v1/bins/labels/", {"bins": [str(shelf.pk)]}, format="json")
    assert response.status_code == 200, response.content[:200]
    assert response["Content-Type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")
    too_many = api_client.post(
        "/api/v1/bins/labels/", {"bins": [str(shelf.pk)] * 101}, format="json"
    )
    assert too_many.status_code == 400


def test_item_labels(api_client, storekeeper, bearing):
    api_client.force_authenticate(storekeeper)
    response = api_client.post("/api/v1/items/labels/", {"items": [str(bearing.pk)]}, format="json")
    assert response.status_code == 200
    assert response.content.startswith(b"%PDF")


def test_scan_a_bin_label(api_client, storekeeper, store, shelf):
    body = scan(api_client, storekeeper, "BIN:MAG-SFX:A-01-01").json()
    assert (body["kind"], body["id"], body["warehouse"]) == ("bin", str(shelf.pk), str(store.pk))


def test_scan_an_item_label_code_or_reference(api_client, storekeeper, bearing):
    references.add_reference(bearing, reference_type="OEM", reference="SKF 6205-2RSH")
    for code in (f"ITEM:{bearing.code}", bearing.code.lower(), "skf 62052rsh"):
        body = scan(api_client, storekeeper, code).json()
        assert (body["kind"], body["id"]) == ("item", str(bearing.pk)), code


def test_scan_a_lot(api_client, storekeeper, grease, store):
    stock.receive(
        grease,
        store,
        Decimal(5),
        Decimal("12"),
        user=None,
        lot_number="GR-2611",
        expires_on=timezone.localdate() + timedelta(days=200),
    )
    body = scan(api_client, storekeeper, "gr-2611").json()
    assert (body["kind"], body["item"]) == ("lot", str(grease.pk))


def test_scan_a_machine_qr_or_code(api_client, storekeeper, machine):
    for code in (f"https://gmao.example/assets/{machine.pk}", "pr-400"):
        body = scan(api_client, storekeeper, code).json()
        assert (body["kind"], body["id"]) == ("asset", str(machine.pk)), code


def test_unknown_or_unreadable_code(api_client, org, storekeeper, machine):
    assert scan(api_client, storekeeper, "NOPE-123").status_code == 404
    from apps.assets.services import assets

    elsewhere = assets.create_asset(
        site=SiteFactory(organisation=org, code="SOU"),
        node_type="MACHINE",
        asset_class=machine.asset_class,
        code="RS-99",
        name="Robot",
    )
    assert scan(api_client, storekeeper, elsewhere.code).status_code == 404
