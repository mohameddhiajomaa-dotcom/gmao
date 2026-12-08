import csv
import io

import pytest

from apps.core.tests.factories import SiteFactory
from apps.inventory.services import categories, items
from apps.inventory.tests.conftest import BEARING_6205

pytestmark = pytest.mark.django_db

URL = "/api/v1/items/"


@pytest.fixture
def bearing(org, bearings, pce):
    return items.create_item(
        organisation=org,
        category=bearings,
        stock_unit=pce,
        attributes=BEARING_6205,
        criticality="VITAL",
        is_strategic=True,
    )


@pytest.fixture
def belt(org, belts, pce):
    return items.create_item(
        organisation=org, category=belts, stock_unit=pce, attributes={"profile": "SPA"}
    )


def test_a_storekeeper_on_all_sites_creates_an_item(api_client, make_member, bearings, pce):
    api_client.force_authenticate(make_member("storekeeper"))
    payload = {
        "category": str(bearings.id),
        "stock_unit": str(pce.id),
        "attributes": {"ref": "6206-2RS", "d": "30", "D": "62", "B": "16"},
    }
    response = api_client.post(URL, payload, format="json")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["code"], body["name"]) == ("MEC-ROU-00001", "Roulement à billes 6206-2RS 30x62x16")
    assert (body["category_full_code"], body["family_name"], body["stock_unit_code"]) == (
        "MEC-ROU",
        "Mécanique",
        "pce",
    )
    assert body["review_status"] == "OK"


def test_the_code_cannot_change_after_creation(api_client, admin, bearing):
    api_client.force_authenticate(admin)
    response = api_client.patch(
        f"{URL}{bearing.id}/", {"code": "AUTRE", "storage_conditions": "Au sec"}, format="json"
    )
    assert response.status_code == 200
    assert (response.json()["code"], response.json()["storage_conditions"]) == (
        "MEC-ROU-00001",
        "Au sec",
    )


def test_a_technician_reads_but_does_not_create(api_client, make_member, bearing, pce):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(URL).json()["count"] == 1
    payload = {"category": str(bearing.category_id), "stock_unit": str(pce.id), "name": "X"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_a_buyer_cannot_change_the_item(api_client, make_member, bearing):
    api_client.force_authenticate(make_member("buyer"))
    assert api_client.get(f"{URL}{bearing.id}/").status_code == 200
    response = api_client.patch(f"{URL}{bearing.id}/", {"name": "X"}, format="json")
    assert response.status_code == 403


def test_a_storekeeper_limited_to_one_site_cannot_create(api_client, make_member, org, bearings):
    api_client.force_authenticate(make_member("storekeeper", site=SiteFactory(organisation=org)))
    assert api_client.post(URL, {"category": str(bearings.id)}, format="json").status_code == 403


def test_the_family_filter_includes_its_subfamilies(api_client, admin, org, bearing, belt):
    electrical = categories.create_category(
        organisation=org, code="ELE", name="Électrique", technical_family="ELECTRICAL"
    )
    api_client.force_authenticate(admin)
    by_family = api_client.get(URL, {"category": str(bearing.category.parent_id)}).json()
    assert [row["code"] for row in by_family["results"]] == ["MEC-COU-00001", "MEC-ROU-00001"]
    by_sub = api_client.get(URL, {"category": str(bearing.category_id)}).json()
    assert by_sub["count"] == 1
    assert api_client.get(URL, {"category": str(electrical.id)}).json()["count"] == 0
    technical = api_client.get(URL, {"technical_family": "MECHANICAL"}).json()
    assert technical["count"] == 2


def test_classification_filters(api_client, admin, bearing, belt):
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"is_strategic": "true"}).json()["count"] == 1
    assert api_client.get(URL, {"criticality": "VITAL"}).json()["results"][0]["id"] == str(
        bearing.id
    )
    assert api_client.get(URL, {"review_status": "TO_REVIEW"}).json()["count"] == 0


def test_the_export_lists_the_catalogue(api_client, admin, bearing):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "csv"})
    assert response.status_code == 200
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][:5] == ["Code", "Désignation", "Famille", "Sous-famille", "Unité de sortie"]
    assert rows[1][:2] == ["MEC-ROU-00001", "Roulement à billes 6205-2RS 25x52x15"]


def test_the_global_search_finds_items_without_accents(api_client, admin, bearing):
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "roulement a billes", "types": "items"})
    assert [row["link"] for row in results.json()] == [f"/items/{bearing.id}"]


def test_documents_attach_to_an_item(api_client, admin, bearing):
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/documents/", {"target": f"inventory.item:{bearing.id}"})
    assert response.status_code == 200


def test_item_changes_are_in_the_history(api_client, admin, bearing):
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{bearing.id}/", {"criticality": "IMPORTANT"}, format="json")
    entries = api_client.get(f"{URL}{bearing.id}/history/").json()["results"]
    change = next(c for c in entries[0]["changes"] if c["field"] == "criticality")
    assert (change["old"], change["new"]) == ("VITAL", "IMPORTANT")
    # Historique lisible (retour du 2026-11-16) : libellés des choix, noms au lieu des
    # identifiants, nature de la valeur pour la mise en forme.
    assert (change["old_display"], change["new_display"]) == ("Vitale", "Importante")
    assert change["kind"] == "text"


def test_history_shows_names_instead_of_identifiers(api_client, admin, bearing, box):
    api_client.force_authenticate(admin)
    api_client.patch(
        f"{URL}{bearing.id}/",
        {"purchase_unit": str(box.id), "purchase_factor": "10", "is_strategic": True},
        format="json",
    )
    entries = api_client.get(f"{URL}{bearing.id}/history/").json()["results"]
    changes = {
        change["field"]: change for entry in reversed(entries) for change in entry["changes"]
    }
    assert changes["purchase_unit"]["new_display"] == str(box)
    assert changes["purchase_unit"]["old_display"] is None
    assert changes["purchase_factor"]["kind"] == "number"
    assert (changes["is_strategic"]["kind"], changes["is_strategic"]["new_display"]) == (
        "bool",
        "Oui",
    )


def test_items_can_be_saved_as_a_view(api_client, admin):
    api_client.force_authenticate(admin)
    payload = {"resource": "items", "name": "Vitales", "filters": {"criticality": "VITAL"}}
    assert api_client.post("/api/v1/saved-views/", payload, format="json").status_code == 201
