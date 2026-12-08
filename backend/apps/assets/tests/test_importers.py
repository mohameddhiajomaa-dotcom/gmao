from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.assets.models import Asset
from apps.core import importers
from apps.locations import services as locations
from apps.locations.models import Location

pytestmark = pytest.mark.django_db


@pytest.fixture
def run(api_client, admin, run_import):
    """CSV « ; » construit depuis des dictionnaires {en-tête: valeur} ; renvoie la tâche (JSON)."""

    def send(resource: str, rows: list[dict]) -> dict:
        headers = [str(column.header) for column in importers.get(resource).columns]
        lines = [";".join(headers)] + [";".join(row.get(h, "") for h in headers) for row in rows]
        content = SimpleUploadedFile(
            f"{resource}.csv", ("\n".join(lines) + "\n").encode("utf-8"), content_type="text/csv"
        )
        api_client.force_authenticate(admin)
        job = run_import(content, resource=resource).json()
        return api_client.get(f"/api/v1/imports/{job['id']}/").json()

    return send


def test_locations_are_imported_in_file_order(run, site):
    job = run(
        "locations",
        [
            {"Site": "SFX", "Code": "BAT-D", "Désignation": "Bâtiment D", "Type": "Bâtiment"},
            {
                "Site": "SFX",
                "Code": "D-N0",
                "Désignation": "RDC",
                "Type": "Niveau",
                "Parent": "BAT-D",
                "N° d'étage": "0",
            },
        ],
    )
    assert (job["status"], job["rows_ok"], job["errors"]) == ("DONE", 2, [])
    floor = Location.objects.get(code="D-N0")
    assert (floor.parent.code, floor.floor_number) == ("BAT-D", 0)


def test_a_location_with_a_wrong_order_is_reported_on_its_type(run, site):
    job = run(
        "locations",
        [
            {"Site": "SFX", "Code": "L-9", "Désignation": "Ligne", "Type": "Ligne"},
            {
                "Site": "SFX",
                "Code": "B-9",
                "Désignation": "Bât",
                "Type": "Bâtiment",
                "Parent": "L-9",
            },
            {"Site": "XXX", "Code": "B-8", "Désignation": "Bât", "Type": "Bâtiment"},
        ],
    )
    assert job["rows_ok"] == 1
    assert [(e["row"], e["column"]) for e in job["errors"]] == [(3, "Parent"), (4, "Site")]
    assert job["errors"][1]["message"] == "Site inconnu : XXX."


def test_a_component_with_an_unknown_parent_fails_alone(run, site, machine, motor):
    job = run(
        "components",
        [
            {
                "Site": "SFX",
                "Parent (code)": "INCONNU",
                "Code": "X-1",
                "Désignation": "X",
                "Nature": "Composant",
                "Type (code)": "MOT",
            },
            {
                "Site": "SFX",
                "Parent (code)": "PR-400",
                "Code": "PR-400-M9",
                "Désignation": "Moteur",
                "Nature": "Composant",
                "Type (code)": "MOT",
                "Durée de vie": "35000",
                "Unité de durée": "Heures",
            },
        ],
    )
    assert job["rows_ok"] == 1
    assert job["errors"] == [
        {"row": 2, "column": "Parent (code)", "message": "Parent inconnu : INCONNU."}
    ]
    assert Asset.objects.get(code="PR-400-M9").expected_life_value == Decimal("35000")


def test_machines_are_created_with_attributes_and_dates(run, site, line, press):
    job = run(
        "assets",
        [
            {
                "Site": "SFX",
                "Code": "PR-800",
                "Désignation": "Presse 800 t",
                "Famille (code)": "PRS",
                "Emplacement (code)": "A-E1",
                "Mise en service": "15/03/2021",
                "Attributs": "force_t=800",
                "Coût horaire d'arrêt": "1 200,500",
            }
        ],
    )
    machine = Asset.objects.get(code="PR-800")
    assert (
        job["rows_ok"],
        machine.attributes,
        machine.commissioning_date,
        machine.downtime_cost_per_hour,
        machine.location.code,
    ) == (1, {"force_t": 800}, date(2021, 3, 15), Decimal("1200.500"), "A-E1")


def test_a_bad_attribute_is_reported_on_its_column(run, site, press):
    job = run(
        "assets",
        [
            {
                "Site": "SFX",
                "Code": "PR-801",
                "Désignation": "P",
                "Famille (code)": "PRS",
                "Attributs": "force_t=lourd",
            }
        ],
    )
    assert job["errors"] == [
        {"row": 2, "column": "Attributs", "message": "force_t : Nombre attendu."}
    ]


def test_an_existing_machine_is_updated_and_its_move_recorded(run, site, machine):
    locations.create_location(site=site, code="A-E2", name="E2", location_type="LINE")
    job = run(
        "assets",
        [
            {
                "Site": "SFX",
                "Code": "PR-400",
                "Désignation": "Presse 400 t (révisée)",
                "Famille (code)": "PRS",
                "Emplacement (code)": "A-E2",
            }
        ],
    )
    assert job["errors"] == []
    machine.refresh_from_db()
    assert (machine.name, machine.location.code, machine.attributes) == (
        "Presse 400 t (révisée)",
        "A-E2",
        {"force_t": 400},
    )
    assert machine.movements.get().reason == "Import"


def test_the_importers_are_offered_to_all_sites_managers_only(api_client, make_member, site):
    resources = {"locations", "assets", "components"}
    api_client.force_authenticate(make_member("maintenance_manager"))
    offered = {r["resource"] for r in api_client.get("/api/v1/imports/resources/").json()}
    assert resources <= offered
    api_client.force_authenticate(make_member("maintenance_manager", site=site))
    offered = {r["resource"] for r in api_client.get("/api/v1/imports/resources/").json()}
    assert not resources & offered
