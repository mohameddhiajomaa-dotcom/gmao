import csv
import io
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core import importers
from apps.core.models import Company
from apps.inventory.models import Item

pytestmark = pytest.mark.django_db

IMPORTS = "/api/v1/imports/"


@pytest.fixture
def run(api_client, admin, run_import):
    """CSV « ; » construit depuis des dictionnaires {en-tête: valeur} ; renvoie la tâche (JSON)."""

    def send(rows: list[dict]) -> dict:
        headers = [str(column.header) for column in importers.get("items").columns]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")  # la cellule « Attributs » contient des « ; »
        writer.writerow(headers)
        writer.writerows([row.get(h, "") for h in headers] for row in rows)
        content = SimpleUploadedFile(
            "items.csv", buffer.getvalue().encode("utf-8"), content_type="text/csv"
        )
        api_client.force_authenticate(admin)
        job = run_import(content, resource="items").json()
        return api_client.get(f"{IMPORTS}{job['id']}/").json()

    return send


@pytest.fixture
def makers(org):
    Company.objects.create(organisation=org, code="TI-00001", name="SKF", types=[])
    Company.objects.create(organisation=org, code="TI-00002", name="Schuler", types=[])


BEARING = {
    "Famille (code)": "MEC",
    "Sous-famille (code)": "ROU",
    "Unité de sortie": "pce",
    "Criticité": "Vitale",
    "Type": "stratégique, réparable",
    "Attributs": "ref=6205-2RS; d=25; D=52; B=15",
    "Réf. OEM": "6205-2RSH",
    "Fabricant OEM": "SKF",
    "Réf. constructeur": "0815-4471",
    "Constructeur": "Schuler",
}


def test_valid_rows_create_items_with_their_references(run, bearings, makers):
    grease = {
        **BEARING,
        "Désignation": "Roulement étanche",
        "Unité d'achat": "boîte",
        "Facteur": "10",
        "Réf. constructeur": "",
        "Constructeur": "",
        "Coût de référence": "12,500",
    }
    job = run([BEARING, grease])
    assert (job["status"], job["rows_ok"], job["errors"]) == ("DONE", 2, [])
    first, second = Item.objects.order_by("code")
    assert (first.code, first.name) == ("MEC-ROU-00001", "Roulement à billes 6205-2RS 25x52x15")
    assert (first.criticality, first.is_strategic, first.is_repairable, first.is_consumable) == (
        "VITAL",
        True,
        True,
        False,
    )
    assert sorted((r.reference_type, r.company.name) for r in first.references.all()) == [
        ("MACHINE_BUILDER", "Schuler"),
        ("OEM", "SKF"),
    ]
    assert (second.name, second.purchase_unit.code, second.purchase_factor) == (
        "Roulement étanche",
        "boîte",
        Decimal("10"),
    )
    assert second.reference_cost == Decimal("12.5")


def test_errors_are_reported_on_their_column(run, bearings, makers):
    job = run(
        [
            {**BEARING, "Sous-famille (code)": "XXX"},
            {**BEARING, "Unité de sortie": "tonneau"},
            {**BEARING, "Attributs": "d=vingt"},
        ]
    )
    assert job["rows_ok"] == 0
    assert [(e["row"], e["column"]) for e in job["errors"]] == [
        (2, "Sous-famille (code)"),
        (3, "Unité de sortie"),
        (4, "Attributs"),
    ]
    assert job["errors"][0]["message"] == "Sous-famille inconnue : MEC-XXX."


def test_an_existing_code_updates_the_item_and_keeps_empty_cells(run, bearings, makers):
    run([BEARING])
    job = run(
        [
            {
                "Code": "mec-rou-00001",
                "Famille (code)": "MEC",
                "Sous-famille (code)": "ROU",
                "Unité de sortie": "pce",
                "Criticité": "Importante",
                "Réf. OEM": "6205-2RSH",
                "Fabricant OEM": "SKF",
            }
        ]
    )
    assert (job["rows_ok"], job["errors"]) == (1, [])
    item = Item.objects.get()
    assert (item.criticality, item.is_strategic, item.attributes["d"]) == ("IMPORTANT", True, 25)
    assert item.references.count() == 2  # la référence OEM existante n'est pas doublée


def test_the_import_is_offered_to_a_storekeeper_but_not_to_a_technician(api_client, make_member):
    api_client.force_authenticate(make_member("storekeeper"))
    offered = [row["resource"] for row in api_client.get(f"{IMPORTS}resources/").json()]
    assert "items" in offered
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(f"{IMPORTS}resources/").json() == []


def test_audit_31_updating_an_item_needs_the_change_right(
    api_client, run_import, make_custom_member, bearings, makers
):
    from apps.inventory.models import Item as ItemModel

    user = make_custom_member("inventory.add_item", "inventory.view_item")
    headers = [str(column.header) for column in importers.get("items").columns]

    def send(rows):
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(headers)
        writer.writerows([row.get(h, "") for h in headers] for row in rows)
        content = SimpleUploadedFile("items.csv", buffer.getvalue().encode("utf-8"))
        api_client.force_authenticate(user)
        job = run_import(content, resource="items").json()
        return api_client.get(f"{IMPORTS}{job['id']}/").json()

    created = send([{**BEARING, "Désignation": "Roulement étanche"}])
    assert created["rows_ok"] == 1, created
    code = ItemModel.objects.get(name="Roulement étanche").code
    updated = send([{**BEARING, "Code": code, "Désignation": "Roulement renommé"}])
    assert updated["rows_ok"] == 0
    assert ItemModel.objects.filter(name="Roulement étanche").exists()
