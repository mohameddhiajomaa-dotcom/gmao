"""API des unités sérialisées (lot 20.1, E74)."""

from decimal import Decimal

import pytest

from apps.core.tests.factories import SiteFactory
from apps.inventory.models import SerialState, SerialUnit
from apps.inventory.services import stock

pytestmark = pytest.mark.django_db
URL = "/api/v1/"
D = Decimal


@pytest.fixture
def storekeeper(make_member, site):
    return make_member("storekeeper", site)


@pytest.fixture
def technician(make_member, site):
    return make_member("technician", site)


@pytest.fixture
def received(motor, store):
    stock.receive(motor, store, D(2), D("1800"), user=None, serial_numbers=["SN-1", "SN-2"])
    return motor


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(URL + path, body, format="json")


def test_receive_with_serial_numbers(api_client, storekeeper, motor, store):
    response = call(
        api_client,
        storekeeper,
        "post",
        "stock-movements/receive/",
        {
            "item": str(motor.pk),
            "warehouse": str(store.pk),
            "quantity": "2",
            "unit_cost": "1800",
            "serial_numbers": ["a-1", "a-2"],
        },
    )
    assert response.status_code == 201, response.data
    assert response.data["serial_numbers"] == ["A-1", "A-2"]


def test_receive_missing_numbers_is_a_field_error(api_client, storekeeper, motor, store):
    response = call(
        api_client,
        storekeeper,
        "post",
        "stock-movements/receive/",
        {"item": str(motor.pk), "warehouse": str(store.pk), "quantity": "1", "unit_cost": "5"},
    )
    assert response.status_code == 400
    assert "serial_numbers" in response.data["errors"]


def test_transfer_with_units(api_client, storekeeper, received, store, annex):
    unit = SerialUnit.objects.get(serial_number="SN-1")
    response = call(
        api_client,
        storekeeper,
        "post",
        "stock-movements/transfer/",
        {
            "item": str(received.pk),
            "warehouse": str(store.pk),
            "target": str(annex.pk),
            "quantity": "1",
            "serial_units": [str(unit.pk)],
        },
    )
    assert response.status_code == 201, response.data
    unit.refresh_from_db()
    assert unit.warehouse_id == annex.pk


def test_issue_of_serial_item_refused(api_client, storekeeper, received, store, cost_center):
    response = call(
        api_client,
        storekeeper,
        "post",
        "stock-movements/issue/",
        {
            "item": str(received.pk),
            "warehouse": str(store.pk),
            "quantity": "1",
            "cost_center": str(cost_center.pk),
        },
    )
    assert response.status_code == 400
    assert "Remplacer un composant" in response.data["errors"]["item"][0]


def test_list_and_detail(api_client, technician, received):
    response = call(api_client, technician, "get", f"serial-units/?item={received.pk}")
    assert response.status_code == 200
    assert [row["serial_number"] for row in response.data["results"]] == ["SN-1", "SN-2"]
    row = response.data["results"][0]
    assert (row["state"], row["warehouse_code"], row["can_change"]) == (
        "IN_STOCK",
        "MAG-SFX",
        False,
    )
    events = call(api_client, technician, "get", f"serial-units/{row['id']}/events/")
    assert [event["event_type"] for event in events.data] == ["RECEIVED"]


def test_filter_by_state(api_client, storekeeper, received, store, scrap_reason):
    unit = SerialUnit.objects.get(serial_number="SN-1")
    stock.scrap(received, store, 1, user=None, reason=scrap_reason, serial_units=[unit])
    response = call(api_client, storekeeper, "get", "serial-units/?state=SCRAPPED")
    assert [row["serial_number"] for row in response.data["results"]] == ["SN-1"]


def test_technician_cannot_edit(api_client, technician, storekeeper, received):
    unit = SerialUnit.objects.get(serial_number="SN-1")
    response = call(api_client, technician, "patch", f"serial-units/{unit.pk}/", {"notes": "Bruit"})
    assert response.status_code == 403
    response = call(
        api_client,
        storekeeper,
        "patch",
        f"serial-units/{unit.pk}/",
        {"warranty_end": "2027-06-30", "notes": "Bruit"},
    )
    assert response.status_code == 200, response.data
    unit.refresh_from_db()
    assert str(unit.warranty_end) == "2027-06-30"
    assert unit.events.filter(event_type="EDITED").exists()


def test_units_of_another_site_are_hidden(api_client, make_member, org, received):
    other = SiteFactory(organisation=org, code="SOU")
    outsider = make_member("storekeeper", other)
    response = call(api_client, outsider, "get", "serial-units/")
    assert response.data["results"] == []
    unit = SerialUnit.objects.get(serial_number="SN-1")
    assert call(api_client, outsider, "get", f"serial-units/{unit.pk}/").status_code == 404


def test_scan_resolves_units(api_client, technician, received):
    unit = SerialUnit.objects.get(serial_number="SN-2")
    response = call(api_client, technician, "get", f"scan/?code=SN:{received.code}:sn-2")
    assert (response.status_code, response.data["kind"], response.data["id"]) == (
        200,
        "serial",
        str(unit.pk),
    )
    response = call(api_client, technician, "get", "scan/?code=sn-2")
    assert response.data["kind"] == "serial"


def test_labels_pdf(api_client, technician, received):
    ids = [str(pk) for pk in SerialUnit.objects.values_list("pk", flat=True)]
    response = call(api_client, technician, "post", "serial-units/labels/", {"units": ids})
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"


def test_convert_to_serial(api_client, admin, bearing, store):
    stock.receive(bearing, store, D(2), D("5"), user=None)
    response = call(
        api_client,
        admin,
        "post",
        f"items/{bearing.pk}/convert-to-serial/",
        {"numbers": {str(store.pk): ["R-1"]}},
    )
    assert response.status_code == 200, response.data
    assert response.data == {"units": 2}
    assert SerialUnit.objects.filter(item=bearing, state=SerialState.IN_STOCK).count() == 2


def test_count_line_with_serials(api_client, admin, received, store):
    response = call(
        api_client,
        admin,
        "post",
        "stock-counts/",
        {
            "warehouse": str(store.pk),
            "mode": "ON_DEMAND",
            "selection": {"items": [str(received.pk)]},
        },
    )
    assert response.status_code == 201, response.data
    count = response.data
    line = count["lines"][0] if "lines" in count else None
    if line is None:
        detail = call(api_client, admin, "get", f"stock-counts/{count['id']}/")
        line = detail.data["lines"][0]
    assert line["tracking"] == "SERIAL"
    response = call(
        api_client,
        admin,
        "post",
        f"stock-counts/{count['id']}/lines/{line['id']}/count/",
        {"counted_serials": ["SN-1"]},
    )
    assert response.status_code == 200, response.data
    assert (response.data["counted_qty"], response.data["counted_serials"]) == ("1.000", ["SN-1"])
    assert response.data["expected_serials"] == ["SN-1", "SN-2"]
