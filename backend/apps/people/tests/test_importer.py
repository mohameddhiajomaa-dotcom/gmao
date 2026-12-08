import csv
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core import importers
from apps.people.models import Employee

pytestmark = pytest.mark.django_db


@pytest.fixture
def run(api_client, admin, run_import):
    def send(rows: list[dict]) -> dict:
        headers = [str(column.header) for column in importers.get("employees").columns]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(headers)
        writer.writerows([row.get(h, "") for h in headers] for row in rows)
        content = SimpleUploadedFile("personnel.csv", buffer.getvalue().encode("utf-8"))
        api_client.force_authenticate(admin)
        job = run_import(content, resource="employees").json()
        return api_client.get(f"/api/v1/imports/{job['id']}/").json()

    return send


def person(number, last, first, **extra):
    return {"Site": "SFX", "Matricule": number, "Nom": last, "Prénom": first, **extra}


def test_valid_rows_with_a_manager_defined_above(run, site, titles, trades, maintenance):
    job = run(
        [
            person("M0001", "Trabelsi", "Karim", **{"Fonction (code)": "RESP"}),
            person(
                "M0002",
                "Ben Ali",
                "Amine",
                **{
                    "Fonction (code)": "TECH",
                    "Service (code)": "MAINT",
                    "Responsable (matricule)": "M0001",
                    "Date d'embauche": "15/03/2019",
                    "Contrat": "CDI",
                    "Métiers (codes)": "ELE, MEC",
                },
            ),
            person("M0003", "Jaziri", "Yassine", **{"Contrat": "CDD"}),
        ]
    )
    assert (job["status"], job["rows_ok"], job["errors"]) == ("DONE", 3, [])
    amine = Employee.objects.get(employee_number="M0002")
    assert (amine.manager.employee_number, amine.department.code, amine.category) == (
        "M0001",
        "MAINT",
        "TECHNICIAN",
    )
    assert str(amine.hire_date) == "2019-03-15"
    assert amine.trades.get(is_primary=True).trade.code == "ELE"


def test_errors_are_reported_on_their_column(run, site, titles, contractor):
    job = run(
        [
            {**person("M0010", "A", "B"), "Site": "XXX"},
            person("M0011", "A", "B", **{"Fonction (code)": "INCONNUE"}),
            person("M0012", "A", "B", **{"Responsable (matricule)": "M9999"}),
            person("M0013", "A", "B", **{"Contrat": "Sous-traitant"}),
        ]
    )
    assert job["rows_ok"] == 0
    assert [(e["row"], e["column"]) for e in job["errors"]] == [
        (2, "Site"),
        (3, "Fonction (code)"),
        (4, "Responsable (matricule)"),
        (5, "Société (sous-traitant)"),
    ]


def test_an_existing_number_updates_the_sheet_and_keeps_empty_cells(run, site, titles):
    run([person("M0001", "Trabelsi", "Karim", **{"Fonction (code)": "RESP", "Téléphone": "1"})])
    job = run([person("m0001", "Trabelsi", "Karim", **{"E-mail": "k.trabelsi@demo.tn"})])
    assert (job["rows_ok"], job["errors"]) == (1, [])
    karim = Employee.objects.get()
    assert (karim.job_title.code, karim.work_phone, karim.work_email) == (
        "RESP",
        "1",
        "k.trabelsi@demo.tn",
    )


def test_the_import_is_offered_to_hr_but_not_to_a_technician(api_client, make_member):
    api_client.force_authenticate(make_member("hr"))
    offered = [row["resource"] for row in api_client.get("/api/v1/imports/resources/").json()]
    assert "employees" in offered
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get("/api/v1/imports/resources/").json() == []
