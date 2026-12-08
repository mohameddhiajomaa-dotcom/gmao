import csv
import io

import openpyxl
import pytest

from apps.core.models import Company

pytestmark = pytest.mark.django_db


@pytest.fixture
def companies(org):
    Company.objects.create(
        organisation=org,
        code="TI-00001",
        name="Schuler Pressen GmbH",
        types=["MACHINE_BUILDER"],
        country="DE",
        is_import=True,
        status="APPROVED",
    )
    Company.objects.create(
        organisation=org,
        code="TI-00002",
        name="Lubrifiants du Centre",
        types=["DISTRIBUTOR"],
        status="BLOCKED",
        status_reason="Livraisons non conformes.",
    )


def test_companies_export_to_excel_with_the_list_filters(api_client, admin, companies):
    api_client.force_authenticate(admin)

    response = api_client.get(
        "/api/v1/companies/export/", {"file_format": "xlsx", "status": "BLOCKED"}
    )

    assert response.status_code == 200
    assert (
        response["Content-Type"]
        == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    assert 'filename="companies-' in response["Content-Disposition"]
    sheet = openpyxl.load_workbook(io.BytesIO(response.content)).active
    rows = list(sheet.iter_rows(values_only=True))
    assert rows[0][:3] == ("Code", "Raison sociale", "Types")
    assert [row[1] for row in rows[1:]] == ["Lubrifiants du Centre"]


def test_csv_export_is_readable_by_a_french_excel(api_client, admin, companies):
    api_client.force_authenticate(admin)

    content = api_client.get("/api/v1/companies/export/", {"file_format": "csv"}).content

    assert content.startswith("﻿".encode())
    rows = list(csv.reader(io.StringIO(content.decode("utf-8-sig")), delimiter=";"))
    schuler = next(row for row in rows if row[0] == "TI-00001")
    assert "Constructeur de machines" in schuler and "Oui" in schuler


def test_an_unknown_file_format_is_refused(api_client, admin):
    api_client.force_authenticate(admin)
    assert (
        "file_format"
        in api_client.get("/api/v1/sites/export/", {"file_format": "pdf"}).json()["errors"]
    )


def test_the_export_follows_the_list_permission(api_client, make_member, org):
    from apps.core.tests.factories import SiteFactory

    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get("/api/v1/companies/export/", {"file_format": "xlsx"}).status_code == 403


def test_users_export_lists_their_roles(api_client, admin):
    api_client.force_authenticate(admin)
    sheet = openpyxl.load_workbook(
        io.BytesIO(api_client.get("/api/v1/users/export/", {"file_format": "xlsx"}).content)
    ).active
    assert any(
        "Administrateur (tous les sites)" in str(cell)
        for row in sheet.iter_rows(values_only=True)
        for cell in row
    )
