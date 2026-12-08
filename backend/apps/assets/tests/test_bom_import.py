from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.assets.models import BomLine
from apps.assets.services import assets, bom_import
from apps.core.models import Company, UnitOfMeasure
from apps.inventory.models import Item
from apps.inventory.services import references

pytestmark = pytest.mark.django_db

HEADERS = ["Qté", "Description", "Part number", "Pos."]


@pytest.fixture
def schuler_machine(org, machine):
    schuler = Company.objects.create(
        organisation=org, code="TI-00001", name="Schuler Pressen GmbH", types=["MACHINE_BUILDER"]
    )
    return assets.update_asset(machine, expected_version=machine.version, manufacturer=schuler)


@pytest.fixture
def catalogue_refs(org, catalogue):
    schuler = Company.objects.filter(organisation=org, name="Schuler Pressen GmbH").first()
    references.add_reference(
        catalogue["bearing"],
        reference_type="MACHINE_BUILDER",
        reference="0815-4471",
        company=schuler,
    )
    for item in (catalogue["motor"], catalogue["seal"]):
        references.add_reference(item, reference_type="OTHER", reference="DUP-1")
    return catalogue


def sheet(rows, headers=HEADERS, name="liste.xlsx"):
    return SimpleUploadedFile(name, bom_import.write_sheet(headers, rows))


def constructor_list(catalogue):
    return [
        ["2", "Roulement", catalogue["bearing"].code, "A-1"],
        ["4", "Roulement Schuler", "0815 4471", "A-12"],
        ["1", "Vérin spécial", "XYZ-999", "B-3"],
        ["2,5", "Graisse", catalogue["grease"].code, "C-1"],
        ["", "Joint", catalogue["seal"].code, "C-2"],
        ["", "", "", ""],
        ["1", "Douteux", "DUP-1", "D-1"],
    ]


def test_the_preview_matches_each_line_without_writing(schuler_machine, catalogue_refs):
    result = bom_import.preview(schuler_machine, sheet(constructor_list(catalogue_refs)))
    rows = result["rows"]
    assert [(row["row"], row["status"], row["matched_by"]) for row in rows] == [
        (2, "MATCHED", "CODE"),
        (3, "MATCHED", "REFERENCE"),
        (4, "UNKNOWN", None),
        (5, "MATCHED", "CODE"),
        (6, "ERROR", "CODE"),
        (8, "AMBIGUOUS", "REFERENCE"),  # candidats trouvés par leurs références
    ]
    assert rows[1]["item"]["code"] == catalogue_refs["bearing"].code
    assert rows[3]["quantity"] == Decimal("2.5")
    assert rows[4]["errors"] == ["Quantité invalide."]
    assert len(rows[5]["candidates"]) == 2
    assert result["summary"] == {"matched": 3, "ambiguous": 1, "unknown": 1, "errors": 1}
    assert BomLine.objects.count() == 0


def test_a_list_without_quantity_column_is_refused(machine, catalogue):
    with pytest.raises(Exception) as error:
        bom_import.preview(machine, sheet([["A-1", "X"]], headers=["Pos.", "Part number"]))
    assert error.value.message_dict["file"] == ["Colonnes introuvables : Quantité."]


def test_an_unreadable_file_is_refused(machine):
    upload = SimpleUploadedFile("liste.xlsx", b"PK\x03\x04 pas un classeur")
    with pytest.raises(Exception) as error:
        bom_import.preview(machine, upload)
    assert "file" in error.value.message_dict


def test_confirm_creates_the_unknown_item_and_the_lines(org, schuler_machine, catalogue_refs):
    pce = UnitOfMeasure.objects.get(organisation=org, code="pce")
    rows = [
        {
            "position_ref": "A-1",
            "reference": catalogue_refs["bearing"].code,
            "quantity": "2",
            "item": catalogue_refs["bearing"].id,
        },
        {
            "position_ref": "B-3",
            "reference": "XYZ-999",
            "quantity": "1",
            "create": {
                "category": catalogue_refs["bearing"].category_id,
                "stock_unit": pce.id,
                "name": "Vérin spécial Schuler",
            },
        },
        {
            "position_ref": "C-1",
            "reference": "",
            "quantity": "2.5",
            "item": catalogue_refs["grease"].id,
        },
    ]
    result = bom_import.confirm(schuler_machine, rows, user=None)
    assert result == {"created_items": 1, "added_lines": 3, "updated_lines": 0}
    created = Item.objects.get(name="Vérin spécial Schuler")
    assert created.code.startswith("MEC-ROU-")
    ref = created.references.get()
    assert (ref.reference_type, ref.reference, ref.company.name) == (
        "MACHINE_BUILDER",
        "XYZ-999",
        "Schuler Pressen GmbH",
    )
    assert set(BomLine.objects.values_list("source", flat=True)) == {"IMPORT"}
    # Le code interne n'est pas recopié comme référence constructeur.
    assert (
        not catalogue_refs["bearing"]
        .references.filter(
            reference_type="MACHINE_BUILDER", reference=catalogue_refs["bearing"].code
        )
        .exists()
    )

    again = bom_import.confirm(
        schuler_machine,
        [
            {
                "position_ref": "a-1",
                "reference": "",
                "quantity": "3",
                "item": catalogue_refs["bearing"].id,
            }
        ],
        user=None,
    )
    assert again == {"created_items": 0, "added_lines": 0, "updated_lines": 1}
    assert BomLine.objects.get(position_ref="A-1").installed_quantity == 3


def test_an_invalid_row_cancels_the_whole_confirmation(schuler_machine, catalogue):
    rows = [
        {"position_ref": "A-1", "reference": "", "quantity": "2", "item": catalogue["bearing"].id},
        {"position_ref": "A-2", "reference": "", "quantity": "0", "item": catalogue["grease"].id},
    ]
    with pytest.raises(Exception) as error:
        bom_import.confirm(schuler_machine, rows, user=None)
    assert "rows.1.quantity" in error.value.message_dict
    assert BomLine.objects.count() == 0


def test_the_api_preview_and_confirm(api_client, make_member, org, schuler_machine, catalogue_refs):
    base = f"/api/v1/assets/{schuler_machine.id}/bom/import/"
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.post(
        f"{base}preview/", {"file": sheet(constructor_list(catalogue_refs))}, format="multipart"
    )
    assert response.status_code == 200, response.json()
    assert response.json()["summary"]["unknown"] == 1
    pce = UnitOfMeasure.objects.get(organisation=org, code="pce")
    create_row = {
        "position_ref": "B-3",
        "reference": "XYZ-999",
        "quantity": "1",
        "create": {
            "category": str(catalogue_refs["bearing"].category_id),
            "stock_unit": str(pce.id),
            "name": "Vérin spécial",
        },
    }
    assert (
        api_client.post(f"{base}confirm/", {"rows": [create_row]}, format="json").status_code == 201
    )

    # Sans droit de création d'article : refus d'une ligne « à créer », accord sinon.
    api_client.force_authenticate(make_member("maintenance_manager", site=schuler_machine.site))
    create_row["position_ref"] = "B-4"
    assert (
        api_client.post(f"{base}confirm/", {"rows": [create_row]}, format="json").status_code == 403
    )
    existing = {
        "position_ref": "Z-1",
        "reference": "",
        "quantity": "1",
        "item": str(catalogue_refs["seal"].id),
    }
    assert (
        api_client.post(f"{base}confirm/", {"rows": [existing]}, format="json").status_code == 201
    )


def test_the_example_file_is_readable(machine):
    content = bom_import.example_content()
    headers, rows = bom_import.read_upload(SimpleUploadedFile("exemple.xlsx", content))
    assert headers[:4] == ["Repère", "Référence", "Désignation", "Quantité"]
    assert len(rows) == 6


def test_a_site_limited_manager_leaves_the_catalogue_references_untouched(
    api_client, make_member, schuler_machine, catalogue
):
    base = f"/api/v1/assets/{schuler_machine.id}/bom/import/"
    api_client.force_authenticate(make_member("maintenance_manager", site=schuler_machine.site))
    row = {
        "position_ref": "Z-9",
        "reference": "SCH-ZZ-1",
        "quantity": "1",
        "item": str(catalogue["seal"].id),
    }
    assert api_client.post(f"{base}confirm/", {"rows": [row]}, format="json").status_code == 201
    assert BomLine.objects.filter(position_ref="Z-9").exists()
    assert not catalogue["seal"].references.filter(reference="SCH-ZZ-1").exists()
