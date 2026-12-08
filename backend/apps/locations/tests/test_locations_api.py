import pytest

from apps.core.tests.factories import SiteFactory
from apps.locations import services
from apps.locations.models import Location

pytestmark = pytest.mark.django_db
URL = "/api/v1/locations/"


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def building(site):
    return services.create_location(
        site=site, code="BAT-A", name="Bâtiment A", location_type="BUILDING"
    )


def test_a_manager_creates_a_floor_in_a_building(api_client, make_member, site, building):
    api_client.force_authenticate(make_member("maintenance_manager"))
    payload = {
        "site": str(site.id),
        "parent": str(building.id),
        "code": "A-N0",
        "name": "Rez-de-chaussée",
        "location_type": "FLOOR",
        "floor_number": 0,
    }
    response = api_client.post(URL, payload, format="json")
    assert response.status_code == 201
    assert response.json()["ancestors"] == [
        {"id": str(building.id), "code": "BAT-A", "name": "Bâtiment A", "location_type": "BUILDING"}
    ]


def test_a_technician_reads_but_cannot_create(api_client, make_member, site, building):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(URL).status_code == 200
    payload = {"site": str(site.id), "code": "BAT-B", "name": "B", "location_type": "BUILDING"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_a_buyer_has_no_access(api_client, make_member, building):
    api_client.force_authenticate(make_member("buyer"))
    assert api_client.get(URL).status_code == 403


def test_another_sites_locations_are_invisible(api_client, make_member, org, site, building):
    other_site = SiteFactory(organisation=org, code="SOU")
    other = services.create_location(
        site=other_site, code="BAT-C", name="C", location_type="BUILDING"
    )
    api_client.force_authenticate(make_member("maintenance_manager", site=site))

    assert [row["code"] for row in api_client.get(URL).json()["results"]] == ["BAT-A"]
    assert api_client.get(f"{URL}{other.id}/").status_code == 404
    payload = {"site": str(other_site.id), "code": "X", "name": "X", "location_type": "BUILDING"}
    assert "site" in api_client.post(URL, payload, format="json").json()["errors"]


def test_a_service_rule_is_reported_on_its_field(api_client, admin, site, building):
    api_client.force_authenticate(admin)
    payload = {
        "site": str(site.id),
        "parent": str(building.id),
        "code": "BAT-B",
        "name": "B",
        "location_type": "BUILDING",
    }
    errors = api_client.post(URL, payload, format="json").json()["errors"]
    assert errors["parent"][0].startswith("« Bâtiment » ne peut pas être placé sous « Bâtiment »")


def test_the_tree_lists_direct_children(api_client, admin, site, building):
    floor = services.create_location(
        site=site,
        parent=building,
        code="A-N0",
        name="RDC",
        location_type="FLOOR",
        floor_number=0,
    )
    services.create_location(
        site=site, parent=floor, code="A-EMB", name="Emboutissage", location_type="ZONE"
    )
    api_client.force_authenticate(admin)

    roots = api_client.get(f"{URL}tree/", {"site": str(site.id)}).json()
    children = api_client.get(f"{URL}tree/", {"parent": str(building.id)}).json()

    assert [(n["code"], n["has_children"]) for n in roots] == [("BAT-A", True)]
    assert [(n["code"], n["floor_number"], n["has_children"]) for n in children] == [
        ("A-N0", 0, True)
    ]
    assert api_client.get(f"{URL}tree/").status_code == 400


def test_move_endpoint_reparents_a_location(api_client, admin, site, building):
    other = services.create_location(site=site, code="BAT-B", name="B", location_type="BUILDING")
    floor = services.create_location(
        site=site, parent=building, code="B-N0", name="RDC", location_type="FLOOR"
    )
    api_client.force_authenticate(admin)
    response = api_client.post(f"{URL}{floor.id}/move/", {"parent": str(other.id)}, format="json")
    assert response.status_code == 200
    assert Location.objects.get(pk=floor.pk).parent_id == other.id


def test_changes_are_in_the_history(api_client, admin, building):
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{building.id}/", {"name": "Bâtiment A — Emboutissage"}, format="json")
    entries = api_client.get(f"{URL}{building.id}/history/").json()["results"]
    name = next(change for change in entries[0]["changes"] if change["field"] == "name")
    assert (name["old"], name["new"]) == ("Bâtiment A", "Bâtiment A — Emboutissage")


def test_export_lists_the_path(api_client, admin, site, building):
    services.create_location(
        site=site, parent=building, code="A-N0", name="RDC", location_type="FLOOR"
    )
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "csv"})
    lines = response.content.decode("utf-8-sig").splitlines()
    assert lines[0] == "Site;Code;Désignation;Type;N° d'étage;Parent;Chemin"
    assert lines[2].endswith(";BAT-A;BAT-A / A-N0")


def test_search_finds_a_location_without_accents(api_client, admin, building):
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "batiment"}).json()
    assert [(r["type"], r["code"]) for r in results] == [("locations", "BAT-A")]


def test_a_document_can_be_attached_to_a_location(api_client, admin, building):
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/documents/", {"target": f"locations.location:{building.id}"})
    assert response.status_code == 200
