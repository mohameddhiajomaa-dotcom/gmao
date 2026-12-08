"""API des compteurs, des relevés, de la durée de vie des composants et import (lot 15)."""

import csv
import io
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.assets.models import Asset, Meter, MeterReading
from apps.assets.services import meters
from apps.core import importers

pytestmark = pytest.mark.django_db


@pytest.fixture
def hours(machine):
    return meters.save_meter(
        Meter(asset=machine, code="H", name="Heures de marche", meter_type="RUNNING_HOURS")
    )


def test_meter_crud_and_readings(api_client, manager_user, machine):
    api_client.force_authenticate(manager_user)
    response = api_client.post(
        "/api/v1/meters/",
        {"asset": str(machine.pk), "code": "CY", "name": "Cycles presse", "meter_type": "CYCLES"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    meter_id = response.json()["id"]
    assert response.json()["unit"] == "cycles"
    url = f"/api/v1/meters/{meter_id}/readings/"
    first = api_client.post(url, {"value": "1000"}, format="json")
    assert first.status_code == 201, first.json()
    lower = api_client.post(url, {"value": "900"}, format="json")
    assert lower.status_code == 400
    assert "value" in lower.json()["errors"]
    listed = api_client.get(url).json()
    assert [row["value"] for row in listed] == ["1000.0"]
    assert api_client.get(f"/api/v1/meters/?asset={machine.pk}").json()["count"] == 1


def test_technician_records_a_reading_but_cannot_create_a_meter(
    api_client, technician_user, technician, machine, hours
):
    api_client.force_authenticate(technician_user)
    created = api_client.post(
        f"/api/v1/meters/{hours.pk}/readings/", {"value": "50"}, format="json"
    )
    assert created.status_code == 201, created.json()
    response = api_client.post(
        "/api/v1/meters/",
        {"asset": str(machine.pk), "code": "X", "name": "X", "meter_type": "OTHER"},
        format="json",
    )
    assert response.status_code == 403


def test_requester_cannot_record(api_client, requester, hours):
    api_client.force_authenticate(requester)
    response = api_client.post(
        f"/api/v1/meters/{hours.pk}/readings/", {"value": "50"}, format="json"
    )
    assert response.status_code == 403


def test_component_life_list(api_client, manager_user, machine, component, hours):
    Asset.objects.filter(pk=component.pk).update(
        expected_life_value=Decimal(1000), expected_life_unit="HOURS"
    )
    start = timezone.now() - timedelta(days=3)
    meters.add_reading(hours, value=Decimal(0), read_at=start)
    meters.add_reading(hours, value=Decimal(930), read_at=start + timedelta(days=1))
    api_client.force_authenticate(manager_user)
    rows = api_client.get(f"/api/v1/assets/{machine.pk}/component-life/").json()
    assert [
        (row["code"], row["usage_since_install"], row["life_pct"], row["alert"]) for row in rows
    ] == [(component.code, "930.0", 93, True)]


def test_import_meter_readings(api_client, run_import, manager_user, machine, hours):
    headers = [str(column.header) for column in importers.get("meter_readings").columns]
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(headers)
    when = (timezone.localdate() - timedelta(days=1)).strftime("%d/%m/%Y")
    rows = [
        {headers[0]: machine.code, headers[1]: "H", headers[2]: "120", headers[3]: when},
        {headers[0]: "INCONNUE", headers[1]: "H", headers[2]: "130", headers[3]: when},
    ]
    writer.writerows([row.get(header, "") for header in headers] for row in rows)
    content = SimpleUploadedFile("releves.csv", buffer.getvalue().encode("utf-8"))
    api_client.force_authenticate(manager_user)
    job = run_import(content, resource="meter_readings").json()
    job = api_client.get(f"/api/v1/imports/{job['id']}/").json()
    assert (job["rows_ok"], len(job["errors"])) == (1, 1), job
    assert MeterReading.objects.get(meter=hours).source == "IMPORT"
