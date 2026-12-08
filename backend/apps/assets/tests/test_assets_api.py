from datetime import date, timedelta

import pytest

from apps.assets.services import assets, classes
from apps.core.tests.factories import SiteFactory
from apps.locations import services as locations

pytestmark = pytest.mark.django_db
URL = "/api/v1/assets/"


def test_a_planner_creates_a_machine_then_a_component(
    api_client, make_member, site, line, press, motor
):
    api_client.force_authenticate(make_member("planner"))
    machine = api_client.post(
        URL,
        {
            "site": str(site.id),
            "node_type": "MACHINE",
            "location": str(line.id),
            "asset_class": str(press.id),
            "code": "PR-630",
            "name": "Presse 630 t",
            "attributes": {"force_t": 630},
        },
        format="json",
    )
    assert machine.status_code == 201
    assert machine.json()["location_path"][-1]["code"] == "A-E1"
    component = api_client.post(
        URL,
        {
            "site": str(site.id),
            "node_type": "COMPONENT",
            "parent": machine.json()["id"],
            "asset_class": str(motor.id),
            "code": "PR-630-M1",
            "name": "Moteur principal",
        },
        format="json",
    )
    assert component.status_code == 201
    body = component.json()
    assert body["machine"]["code"] == "PR-630"
    assert body["ancestors"] == [
        {
            "id": machine.json()["id"],
            "code": "PR-630",
            "name": "Presse 630 t",
            "node_type": "MACHINE",
        }
    ]
    assert body["location_path"][-1]["code"] == "A-E1"


def test_a_technician_reads_but_cannot_edit(api_client, make_member, machine):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(f"{URL}{machine.id}/").status_code == 200
    response = api_client.patch(f"{URL}{machine.id}/", {"name": "X", "version": 1}, format="json")
    assert response.status_code == 403


def test_another_sites_assets_are_invisible_and_unusable(
    api_client, make_member, org, site, machine, motor
):
    other_site = SiteFactory(organisation=org, code="SOU")
    api_client.force_authenticate(make_member("planner", site=other_site))
    assert api_client.get(URL).json()["results"] == []
    assert api_client.get(f"{URL}{machine.id}/").status_code == 404
    payload = {
        "site": str(other_site.id),
        "node_type": "COMPONENT",
        "parent": str(machine.id),
        "asset_class": str(motor.id),
        "code": "M1",
        "name": "M",
    }
    body = api_client.post(URL, payload, format="json").json()
    assert "parent" in body["errors"]


def test_the_location_filter_includes_sub_locations(api_client, admin, site, line, machine):
    building = locations.create_location(
        site=site, code="BAT-A", name="A", location_type="BUILDING"
    )
    locations.move_location(line, building)
    api_client.force_authenticate(admin)
    rows = api_client.get(URL, {"location": str(building.id)}).json()["results"]
    assert [r["code"] for r in rows] == ["PR-400"]


def test_the_family_filter_includes_sub_families(api_client, admin, org, site, press, machine):
    sub = classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="PRS-H", name="Hydraulique", parent=press
    )
    assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=sub,
        code="PR-250",
        name="P",
        attributes={"force_t": 250},
    )
    api_client.force_authenticate(admin)
    rows = api_client.get(URL, {"asset_class": str(press.id)}).json()["results"]
    assert [r["code"] for r in rows] == ["PR-250", "PR-400"]


def test_the_status_filter_accepts_several_values(api_client, admin, site, press, machine):
    stopped = assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=press,
        code="PR-1",
        name="P",
        attributes={"force_t": 1},
    )
    stopped.status = "STOPPED"
    stopped.save()
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"status": "STOPPED,BROKEN_DOWN"}).json()["count"] == 1
    assert api_client.get(URL, {"status": "STOPPED,IN_SERVICE"}).json()["count"] == 2


def test_the_under_warranty_filter(api_client, admin, machine):
    assets.update_asset(machine, expected_version=1, warranty_end=date.today() + timedelta(days=30))
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"under_warranty": "true"}).json()["count"] == 1
    assert api_client.get(URL, {"under_warranty": "false"}).json()["count"] == 0


def test_the_code_filter_is_exact_and_ignores_case(api_client, admin, machine):
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"code": "pr-400"}).json()["count"] == 1
    assert api_client.get(URL, {"code": "PR-40"}).json()["count"] == 0


def test_the_tree_lists_machines_of_a_location_then_children(
    api_client, admin, site, line, machine, motor
):
    assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor,
        code="PR-400-M1",
        name="Moteur",
    )
    api_client.force_authenticate(admin)
    machines = api_client.get(f"{URL}tree/", {"location": str(line.id)}).json()
    children = api_client.get(f"{URL}tree/", {"parent": str(machine.id)}).json()
    assert [(n["code"], n["status"], n["has_children"]) for n in machines] == [
        ("PR-400", "IN_SERVICE", True)
    ]
    assert [n["asset_class_name"] for n in children] == ["Moteur"]
    assert api_client.get(f"{URL}tree/").status_code == 400


def test_concurrent_updates_return_409(api_client, admin, machine):
    api_client.force_authenticate(admin)
    first = api_client.patch(
        f"{URL}{machine.id}/", {"name": "Presse A", "version": 1}, format="json"
    )
    second = api_client.patch(
        f"{URL}{machine.id}/", {"name": "Presse B", "version": 1}, format="json"
    )
    assert (first.status_code, first.json()["version"]) == (200, 2)
    assert (second.status_code, second.json()["code"]) == (409, "stale_version")
    missing = api_client.patch(f"{URL}{machine.id}/", {"name": "Presse C"}, format="json")
    assert missing.json()["errors"]["version"]


def test_the_location_is_read_only_after_creation(api_client, admin, site, machine):
    other = locations.create_location(site=site, code="A-E2", name="E2", location_type="LINE")
    api_client.force_authenticate(admin)
    payload = {"location": str(other.id), "version": 1}
    api_client.patch(f"{URL}{machine.id}/", payload, format="json")
    machine.refresh_from_db()
    assert machine.location.code == "A-E1"


def test_invalid_attributes_are_reported_by_code(api_client, admin, machine):
    api_client.force_authenticate(admin)
    payload = {"attributes": {"force_t": "lourd"}, "version": 1}
    body = api_client.patch(f"{URL}{machine.id}/", payload, format="json").json()
    assert body["errors"]["attributes.force_t"] == ["Nombre attendu."]


def test_search_finds_a_machine_by_serial_number(api_client, admin, machine):
    assets.update_asset(machine, expected_version=1, serial_number="SCH-2018-0412")
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "SCH-2018"}).json()
    assert [r["code"] for r in results] == ["PR-400"]


def test_export_xlsx(api_client, admin, machine):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "xlsx"})
    assert response.status_code == 200
    assert response["Content-Disposition"].endswith('.xlsx"')


def test_export_csv_columns(api_client, admin, machine):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "csv"})
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == (
        "Site;Code;Désignation;Type;Famille ou type;Emplacement;Machine;Constructeur;Modèle;"
        "Année;N° de série;Statut;Criticité;Coût horaire d'arrêt;Fin de garantie"
    )
    assert lines[1].startswith("SFX;PR-400;Presse 400 t;Machine;Presse;A-E1;")


def test_documents_attach_to_a_machine(api_client, admin, machine):
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/documents/", {"target": f"assets.asset:{machine.id}"})
    assert response.status_code == 200


def test_changes_are_in_the_history(api_client, admin, machine):
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{machine.id}/", {"name": "Presse Schuler", "version": 1}, format="json")
    entries = api_client.get(f"{URL}{machine.id}/history/").json()["results"]
    name = next(change for change in entries[0]["changes"] if change["field"] == "name")
    assert name["new"] == "Presse Schuler"


def test_search_puts_the_exact_code_before_longer_codes(api_client, admin, site, press, motor):
    # À note de similarité égale, l'ordre suivrait l'insertion : la machine vient en dernier.
    other = assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=press,
        code="PX-1",
        name="Autre",
        attributes={"force_t": 1},
    )
    for suffix in [f"-C{number:02}" for number in range(30)]:
        assets.create_asset(
            site=site,
            node_type="COMPONENT",
            parent=other,
            asset_class=motor,
            code=f"PR-400{suffix}",
            name="Composant",
        )
    assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=press,
        code="PR-400",
        name="Presse 400 t",
        attributes={"force_t": 400},
    )
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "pr-400", "types": "assets"}).json()
    assert results[0]["code"] == "PR-400"
