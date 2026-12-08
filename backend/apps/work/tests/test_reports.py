"""Lot 25.2 (E80) : rapports PDF et Excel en tâche de fond, avec les droits du demandeur."""

import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone
from openpyxl import load_workbook

from apps.analytics.reports import catalogue
from apps.analytics.tasks import purge_reports
from apps.core.models import LookupValue, Notification, ReportExport
from apps.work.models import WorkOrder

pytestmark = pytest.mark.django_db


@pytest.fixture
def prev_type(org):
    return LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")


@pytest.fixture
def ask(api_client, django_capture_on_commit_callbacks):
    def send(user, code, file_format="XLSX", params=None):
        api_client.force_authenticate(user)
        with django_capture_on_commit_callbacks(execute=True):
            return api_client.post(
                f"/api/v1/reports/{code}/export/",
                {"format": file_format, "params": params or {}},
                format="json",
            )

    return send


def sheet_values(export, title):
    """En-tête puis lignes de données (la note éventuelle sous le tableau est écartée)."""
    workbook = load_workbook(io.BytesIO(export.file.read()))
    rows = [[cell.value for cell in row] for row in workbook[title].iter_rows()]
    return [rows[0], *[row for row in rows[1:] if row[1] is not None]]


def test_catalogue_follows_rights(api_client, technician_user, make_member, site):
    api_client.force_authenticate(technician_user)
    codes = {row["code"] for row in api_client.get("/api/v1/reports/").data}
    assert {"maintenance_monthly", "machine_history", "costs_by_machine"} <= codes
    requester = make_member("requester", site)
    api_client.force_authenticate(requester)
    assert api_client.get("/api/v1/reports/").data == []
    buyer_codes = {report.code for report in catalogue.available(make_member("buyer"))}
    assert "supplier_performance" in buyer_codes


def test_monthly_report_masks_labor_for_a_technician(ask, technician_user, manager_user, make_wo):
    make_wo()
    response = ask(technician_user, "maintenance_monthly")
    assert response.status_code == 201, response.data
    export = ReportExport.objects.get(pk=response.data["id"])
    assert export.status == "DONE" and export.file.name.endswith(".xlsx")
    costs = sheet_values(export, "Coûts par mois")
    labor_column = costs[0].index("Main-d'œuvre")
    assert len(costs) > 1 and all(row[labor_column] == "—" for row in costs[1:])
    assert Notification.objects.filter(
        recipient=technician_user, event_type="REPORT_READY"
    ).exists()
    manager = ReportExport.objects.get(pk=ask(manager_user, "maintenance_monthly").data["id"])
    rows = sheet_values(manager, "Coûts par mois")
    assert any(row[rows[0].index("Main-d'œuvre")] != "—" for row in rows[1:])


def test_download_is_owner_only_and_expires(
    ask, api_client, technician_user, other_technician_user
):
    export_id = ask(technician_user, "maintenance_monthly", "PDF").data["id"]
    url = f"/api/v1/report-exports/{export_id}/download/"
    api_client.force_authenticate(technician_user)
    response = api_client.get(url)
    assert response.status_code == 200
    assert b"".join(response.streaming_content).startswith(b"%PDF")
    api_client.force_authenticate(other_technician_user)
    assert api_client.get(url).status_code == 404
    ReportExport.objects.filter(pk=export_id).update(expires_at=timezone.now() - timedelta(hours=1))
    assert purge_reports() == 1
    export = ReportExport.objects.get(pk=export_id)
    assert export.status == "EXPIRED" and not export.file
    api_client.force_authenticate(technician_user)
    assert api_client.get(url).status_code == 410


def test_refusals_and_failure(ask, make_member, site, technician_user, monkeypatch):
    assert ask(make_member("requester", site), "maintenance_monthly").status_code == 403
    assert ask(technician_user, "machine_history").status_code == 400  # machine exigée
    assert ask(technician_user, "maintenance_monthly", "DOCX").status_code == 400

    def broken(*args, **kwargs):
        raise RuntimeError("rendu impossible")

    monkeypatch.setattr(catalogue, "build", broken)
    export = ReportExport.objects.get(pk=ask(technician_user, "maintenance_monthly").data["id"])
    assert export.status == "FAILED" and "rendu impossible" in export.error
    assert Notification.objects.filter(
        recipient=technician_user, event_type="REPORT_READY"
    ).exists()


@pytest.mark.parametrize("file_format", ["PDF", "XLSX"])
def test_every_report_renders(ask, admin, machine, make_wo, store, motor, file_format):
    make_wo()
    for report in catalogue.available(admin):
        params = {"asset": str(machine.pk)} if report.code == "machine_history" else {}
        response = ask(admin, report.code, file_format, params)
        assert response.status_code == 201, (report.code, response.data)
        export = ReportExport.objects.get(pk=response.data["id"])
        assert export.status == "DONE", (report.code, export.error)
        head = export.file.read(4)
        assert head == (b"%PDF" if file_format == "PDF" else b"PK\x03\x04"), report.code


def test_pdf_bar_widths_are_valid_css():
    from apps.analytics.reports.document import Column, Document, Section, pdf_html

    document = Document(
        "Essai",
        "période",
        sections=[
            Section(
                "Barres",
                [Column("Nom"), Column("Valeur", True)],
                [["a", 1.5], ["b", 3]],
                bar_column=1,
            )
        ],
    )
    html = pdf_html(document, organisation="Org", user="Moi")
    assert "width: 15.0mm" in html and "width: 30.0mm" in html and ",0mm" not in html


def test_costs_by_machine_counts_every_work_order(ask, manager_user, machine, make_wo, prev_type):
    order = make_wo(wo_type=prev_type, title="Graissage")
    WorkOrder.objects.filter(pk=order.pk).update(
        base_state="CLOSED",
        actual_end=timezone.now() - timedelta(days=3),
        labor_cost=Decimal(40),
        parts_cost=Decimal(60),
        service_cost=Decimal(0),
        total_cost=Decimal(100),
    )
    export = ReportExport.objects.get(pk=ask(manager_user, "costs_by_machine").data["id"])
    rows = sheet_values(export, "Coûts par machine")
    header = rows[0]
    row = next(row for row in rows[1:] if row[header.index("Code")] == machine.code)
    assert row[header.index("Total")] == 100
    assert row[header.index("Pièces")] == 60
