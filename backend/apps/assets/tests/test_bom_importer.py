import csv
import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.assets.models import BomLine
from apps.assets.services import status
from apps.core import importers

pytestmark = pytest.mark.django_db


@pytest.fixture
def run(api_client, admin, run_import):
    def send(rows: list[dict]) -> dict:
        headers = [str(column.header) for column in importers.get("bom").columns]
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(headers)
        writer.writerows([row.get(h, "") for h in headers] for row in rows)
        content = SimpleUploadedFile("bom.csv", buffer.getvalue().encode("utf-8"))
        api_client.force_authenticate(admin)
        job = run_import(content, resource="bom").json()
        return api_client.get(f"/api/v1/imports/{job['id']}/").json()

    return send


def line(node, item, quantity, position=""):
    return {
        "Site": "SFX",
        "Machine ou composant (code)": node,
        "Article (code)": item.code,
        "Quantité installée": quantity,
        "Repère": position,
    }


def test_lines_are_created_then_updated(run, machine, pump_motor, catalogue):
    job = run(
        [
            line("PR-400", catalogue["grease"], "1,5"),
            line("PR-400-M1", catalogue["bearing"], "2", "M1-1"),
        ]
    )
    assert (job["status"], job["rows_ok"], job["errors"]) == ("DONE", 2, [])
    assert set(BomLine.objects.values_list("source", flat=True)) == {"IMPORT"}
    job = run([line("PR-400-M1", catalogue["bearing"], "4", "m1-1")])
    assert job["rows_ok"] == 1
    assert BomLine.objects.get(asset=pump_motor).installed_quantity == 4


def test_errors_are_reported_on_their_column(run, machine, catalogue):
    unknown_item = {**line("PR-400", catalogue["grease"], "1"), "Article (code)": "XXX-000"}
    job = run(
        [
            line("INCONNU", catalogue["grease"], "1"),
            unknown_item,
            line("PR-400", catalogue["grease"], "0"),
        ]
    )
    assert job["rows_ok"] == 0
    assert [(e["row"], e["column"]) for e in job["errors"]] == [
        (2, "Machine ou composant (code)"),
        (3, "Article (code)"),
        (4, "Quantité installée"),
    ]


def test_a_decommissioned_node_is_refused_on_its_line(run, machine, catalogue):
    status.change_status(machine, "DECOMMISSIONED", "Remplacée")
    job = run([line("PR-400", catalogue["grease"], "1")])
    assert job["rows_ok"] == 0
    assert job["errors"][0]["message"] == "La nomenclature d'une machine réformée ne change plus."


def test_the_import_is_offered_to_a_manager_on_all_sites(api_client, make_member):
    api_client.force_authenticate(make_member("maintenance_manager"))
    offered = [row["resource"] for row in api_client.get("/api/v1/imports/resources/").json()]
    assert "bom" in offered


def test_audit_38_updating_a_line_needs_the_change_right(
    api_client, run_import, make_custom_member, machine, pump_motor, catalogue
):
    user = make_custom_member("assets.add_bomline", "assets.view_asset", "inventory.view_item")
    headers = [str(column.header) for column in importers.get("bom").columns]

    def send(rows):
        buffer = io.StringIO()
        writer = csv.writer(buffer, delimiter=";")
        writer.writerow(headers)
        writer.writerows([row.get(h, "") for h in headers] for row in rows)
        content = SimpleUploadedFile("bom.csv", buffer.getvalue().encode("utf-8"))
        api_client.force_authenticate(user)
        job = run_import(content, resource="bom").json()
        return api_client.get(f"/api/v1/imports/{job['id']}/").json()

    assert send([line("PR-400", catalogue["grease"], "1")])["rows_ok"] == 1
    job = send([line("PR-400", catalogue["grease"], "3")])
    assert job["rows_ok"] == 0
    assert BomLine.objects.get().installed_quantity == 1
