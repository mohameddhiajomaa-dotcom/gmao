import csv
import io
from datetime import date
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.core import importers
from apps.people.models import EmployeeRate, LaborRate, PersonalDataAccessLog
from apps.people.services import rates

pytestmark = pytest.mark.django_db


@pytest.fixture
def run(api_client, run_import):
    def send(resource: str, rows: list[dict], user) -> dict:
        headers = [str(column.header) for column in importers.get(resource).columns]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(headers)
        writer.writerows([row.get(header, "") for header in headers] for row in rows)
        content = SimpleUploadedFile(f"{resource}.csv", buffer.getvalue().encode("utf-8"))
        api_client.force_authenticate(user)
        job = run_import(content, resource=resource).json()
        return api_client.get(f"/api/v1/imports/{job['id']}/").json()

    return send


def standard(trade, category, cost, day, **extra):
    return {
        "Métier (code)": trade,
        "Catégorie": category,
        "Coût horaire": cost,
        "Date d'effet": day,
        **extra,
    }


def individual(number, cost, day, **extra):
    return {"Matricule": number, "Coût horaire": cost, "Date d'effet": day, **extra}


def errors(job):
    return [(error["row"], error["column"]) for error in job["errors"]]


def test_standard_rates_over_two_years_close_the_old_one(run, admin, trades):
    job = run(
        "labor_rates",
        [
            standard("MEC", "Technicien", "17,205", "01/01/2025"),
            standard(
                "mec",
                "TECHNICIAN",
                "18.500",
                "01/01/2026",
                Source="ERP",
                **{"Référence externe": "P-1"},
            ),
        ],
        admin,
    )
    assert (job["status"], job["rows_ok"], job["errors"]) == ("DONE", 2, [])
    old, new = LaborRate.objects.order_by("valid_from")
    assert (old.hourly_cost, old.valid_to, old.source) == (
        Decimal("17.205"),
        date(2025, 12, 31),
        "CONTRACT",
    )
    assert (new.valid_to, new.source, new.external_ref) == (None, "ERP", "P-1")


def test_unknown_trade_and_category_are_reported_on_their_column(run, admin, trades):
    job = run(
        "labor_rates",
        [
            standard("XXX", "Technicien", "18", "01/01/2026"),
            standard("MEC", "Stagiaire", "18", "01/01/2026"),
            standard("MEC", "Technicien", "zéro", "01/01/2026"),
        ],
        admin,
    )
    assert errors(job) == [(2, "Métier (code)"), (3, "Catégorie"), (4, "Coût horaire")]


def test_the_same_date_updates_the_cost(run, admin, org, trades):
    rates.add_labor_rate(
        organisation=org,
        trade=trades["MEC"],
        category="TECHNICIAN",
        hourly_cost=Decimal("18.500"),
        valid_from=date(2026, 1, 1),
    )
    job = run("labor_rates", [standard("MEC", "Technicien", "18,750", "01/01/2026")], admin)
    assert (job["rows_ok"], job["errors"]) == (1, [])
    assert list(LaborRate.objects.values_list("hourly_cost", flat=True)) == [Decimal("18.750")]
    overlap = run("labor_rates", [standard("MEC", "Technicien", "17", "01/06/2025")], admin)
    assert errors(overlap) == [(2, "Date d'effet")]


def test_individual_rates_by_number_then_external_ref(run, admin, make_employee):
    first = make_employee("M0001")
    second = make_employee("M0002", external_ref="ERP-77")
    job = run(
        "employee_rates",
        [
            individual("M0001", "21,000", "01/01/2026", Source="ERP"),
            individual("ERP-77", "22", "01/01/2026"),
            individual("M9999", "23", "01/01/2026"),
        ],
        admin,
    )
    assert (job["rows_ok"], errors(job)) == (2, [(4, "Matricule")])
    assert EmployeeRate.objects.get(employee=first).source == "ERP"
    assert EmployeeRate.objects.get(employee=second).hourly_cost == Decimal("22")
    logged = PersonalDataAccessLog.objects.values_list("employee", "action", "fields")
    assert sorted(logged, key=lambda row: str(row[0])) == sorted(
        [(first.id, "UPDATE", ["hourly_rate"]), (second.id, "UPDATE", ["hourly_rate"])],
        key=lambda row: str(row[0]),
    )


def test_who_is_offered_each_import(api_client, admin, make_member, site):
    def offered(user):
        api_client.force_authenticate(user)
        resources = {row["resource"] for row in api_client.get("/api/v1/imports/resources/").json()}
        return {"labor_rates", "employee_rates"} & resources

    assert offered(admin) == {"labor_rates", "employee_rates"}
    assert offered(make_member("maintenance_manager")) == {"labor_rates"}
    assert offered(make_member("maintenance_manager", site=site)) == set()
    assert offered(make_member("hr")) == set()
