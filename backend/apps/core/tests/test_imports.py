import io

import openpyxl
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core.models import Company, ImportJob

pytestmark = pytest.mark.django_db

URL = "/api/v1/imports/"
HEADER = "Raison sociale;Types;Pays;Fabrication (j)\n"


def csv_file(body: str, name="tiers.csv"):
    return SimpleUploadedFile(name, ("﻿" + body).encode("utf-8"), content_type="text/csv")


def test_valid_rows_are_imported_and_invalid_ones_reported(api_client, admin, run_import):
    api_client.force_authenticate(admin)
    body = (
        HEADER + "Hydraulique Sfax;Réparateur;TN;5\n;Distributeur;TN;0\nSKF Tunisie;Vendeur;TN;0\n"
    )

    created = run_import(csv_file(body))

    job = api_client.get(f"{URL}{created.json()['id']}/").json()
    assert (job["status"], job["rows_total"], job["rows_ok"]) == ("DONE", 3, 1)
    assert job["errors"] == [
        {"row": 3, "column": "Raison sociale", "message": "Ce champ est obligatoire."},
        {"row": 4, "column": "Types", "message": "Type inconnu : Vendeur."},
    ]
    company = Company.objects.get(name="Hydraulique Sfax")
    assert (company.types, company.manufacturing_days, company.code) == (
        ["REPAIRER"],
        5,
        "TI-00001",
    )


def test_an_existing_company_is_updated_rather_than_duplicated(api_client, admin, run_import):
    api_client.force_authenticate(admin)
    run_import(csv_file(HEADER + "Hydraulique Sfax;Réparateur;TN;5\n"))
    run_import(csv_file(HEADER + "hydraulique sfax;Réparateur;TN;9\n"))
    assert list(Company.objects.values_list("manufacturing_days", flat=True)) == [9]


def test_a_missing_required_column_fails_the_job(api_client, admin, run_import):
    api_client.force_authenticate(admin)
    job = run_import(csv_file("Pays;Types\nTN;Réparateur\n")).json()
    job = api_client.get(f"{URL}{job['id']}/").json()
    assert job["status"] == "FAILED"
    assert job["errors"] == [
        {"row": 1, "column": "Raison sociale", "message": "Colonne obligatoire absente."}
    ]


def test_an_excel_file_is_accepted(api_client, admin, run_import):
    workbook = openpyxl.Workbook()
    workbook.active.append(["Raison sociale", "Types", "Pays"])
    workbook.active.append(["Siemens", "Fabricant de composants, Distributeur", "Allemagne"])
    buffer = io.BytesIO()
    workbook.save(buffer)
    api_client.force_authenticate(admin)

    run_import(SimpleUploadedFile("tiers.xlsx", buffer.getvalue()))

    company = Company.objects.get(name="Siemens")
    assert (sorted(company.types), str(company.country), company.is_import) == (
        ["COMPONENT_MANUFACTURER", "DISTRIBUTOR"],
        "DE",
        True,
    )


def test_running_a_job_twice_imports_once(admin, run_import, api_client):
    from apps.core.tasks import run_import_job

    api_client.force_authenticate(admin)
    job_id = run_import(csv_file(HEADER + "Festo;Distributeur;TN;0\n")).json()["id"]
    run_import_job(job_id)
    assert Company.objects.filter(name="Festo").count() == 1


def test_a_reader_cannot_import(api_client, make_member, run_import):
    # Le magasinier importe les articles (lot 4.1) : le technicien reste un pur lecteur.
    api_client.force_authenticate(make_member("technician"))
    assert run_import(csv_file(HEADER)).status_code == 403
    assert api_client.get(f"{URL}resources/").json() == []


def test_the_template_lists_the_columns(api_client, admin):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}templates/suppliers/")
    header = next(
        openpyxl.load_workbook(io.BytesIO(response.content)).active.iter_rows(values_only=True)
    )
    assert header[:3] == ("Code", "Raison sociale", "Types")


def test_jobs_are_private_to_their_author(api_client, admin, make_member, run_import):
    api_client.force_authenticate(admin)
    job_id = run_import(csv_file(HEADER + "Festo;Distributeur;TN;0\n")).json()["id"]
    api_client.force_authenticate(make_member("admin"))
    assert api_client.get(f"{URL}{job_id}/").status_code == 404
    assert ImportJob.objects.count() == 1
