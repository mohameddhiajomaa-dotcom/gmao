import csv
import io

import pytest

from apps.assets.services import assets, bom
from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db


def bom_url(asset) -> str:
    return f"/api/v1/assets/{asset.id}/bom/"


@pytest.fixture
def sou_press(org, press):
    return assets.create_asset(
        site=SiteFactory(organisation=org, code="SOU"),
        node_type="MACHINE",
        asset_class=press,
        code="PR-630",
        name="Presse 630 t",
        attributes={"force_t": 630},
    )


def test_a_manager_adds_a_line(api_client, make_member, machine, catalogue):
    api_client.force_authenticate(make_member("maintenance_manager"))
    payload = {
        "item": str(catalogue["bearing"].id),
        "installed_quantity": "2",
        "position_ref": "A-12",
    }
    response = api_client.post(bom_url(machine), payload, format="json")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["item_code"], body["installed_quantity"], body["source"]) == (
        catalogue["bearing"].code,
        "2.000",
        "MANUAL",
    )
    assert [row["position_ref"] for row in api_client.get(bom_url(machine)).json()] == ["A-12"]


def test_a_manager_limited_to_one_site_cannot_change_another_site(
    api_client, make_member, site, sou_press, catalogue
):
    api_client.force_authenticate(make_member("maintenance_manager", site=site))
    payload = {"item": str(catalogue["bearing"].id), "installed_quantity": "1"}
    response = api_client.post(bom_url(sou_press), payload, format="json")
    assert response.status_code in (403, 404)


def test_a_technician_reads_but_does_not_add(api_client, make_member, machine, catalogue):
    bom.add_line(machine, item=catalogue["bearing"], installed_quantity=2)
    api_client.force_authenticate(make_member("technician"))
    assert len(api_client.get(bom_url(machine)).json()) == 1
    payload = {"item": str(catalogue["grease"].id), "installed_quantity": "1"}
    assert api_client.post(bom_url(machine), payload, format="json").status_code == 403


def test_a_requester_without_catalogue_cannot_read_the_bom(api_client, make_member, machine):
    api_client.force_authenticate(make_member("requester"))
    assert api_client.get(bom_url(machine)).status_code == 403


def test_where_used_only_shows_the_sites_of_the_user(
    api_client, make_member, site, machine, sou_press, catalogue
):
    bom.add_line(machine, item=catalogue["bearing"], installed_quantity=2)
    bom.add_line(sou_press, item=catalogue["bearing"], installed_quantity=4)
    url = f"/api/v1/items/{catalogue['bearing'].id}/where-used/"
    api_client.force_authenticate(make_member("technician", site=site))
    rows = api_client.get(url).json()
    assert [(row["machine_code"], row["kind"], row["installed_quantity"]) for row in rows] == [
        ("PR-400", "BOM", "2.000")
    ]
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert len(api_client.get(url).json()) == 2


def test_the_spare_parts_list_and_its_export(api_client, admin, machine, pump_motor, catalogue):
    bom.add_line(pump_motor, item=catalogue["bearing"], installed_quantity=2, position_ref="M1-1")
    api_client.force_authenticate(admin)
    rows = api_client.get(f"/api/v1/assets/{machine.id}/spare-parts/").json()
    assert [(row["kind"], row["asset_code"], row["position_ref"]) for row in rows] == [
        ("BOM", "PR-400-M1", "M1-1")
    ]
    response = api_client.get(
        f"/api/v1/assets/{machine.id}/spare-parts/export/", {"file_format": "csv"}
    )
    assert response.status_code == 200
    lines = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert lines[0][:4] == ["Nœud", "Désignation du nœud", "Nature de la ligne", "Article"]
    assert lines[1][:4] == [
        "PR-400-M1",
        "Moteur de pompe",
        "Nomenclature",
        catalogue["bearing"].code,
    ]


def test_the_component_sheet_carries_its_spare_item(api_client, admin, pump_motor, catalogue):
    api_client.force_authenticate(admin)
    response = api_client.patch(
        f"/api/v1/assets/{pump_motor.id}/",
        {"spare_item": str(catalogue["motor"].id), "version": pump_motor.version},
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert (response.json()["spare_item_code"], response.json()["spare_item_name"]) == (
        catalogue["motor"].code,
        "Moteur 4 kW",
    )


def test_bom_changes_are_audited(api_client, admin, machine, catalogue):
    api_client.force_authenticate(admin)
    payload = {"item": str(catalogue["bearing"].id), "installed_quantity": "2"}
    line = api_client.post(bom_url(machine), payload, format="json").json()
    response = api_client.patch(
        f"{bom_url(machine)}{line['id']}/", {"installed_quantity": "3"}, format="json"
    )
    assert response.json()["installed_quantity"] == "3.000"
    target = f"assets.bomline:{line['id']}"
    entries = api_client.get("/api/v1/audit-log/", {"target": target}).json()["results"]
    assert {entry["action"] for entry in entries} == {"CREATE", "UPDATE"}
