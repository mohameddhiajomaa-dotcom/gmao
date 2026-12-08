"""Lot 27.1 (E82) : API des points de mesure, relevés, tournée, import, alertes."""

from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone

from apps.monitoring.models import Measurement, MeasurementAlert

pytestmark = pytest.mark.django_db
POINTS = "/api/v1/measurement-points/"


def as_user(api_client, user):
    api_client.force_authenticate(user)
    return api_client


def test_points_are_site_scoped(
    api_client, make_point, other_machine, make_member, other_site, site
):
    here = make_point("VIB-1")
    make_point("VIB-9", asset=other_machine)
    client = as_user(api_client, make_member("technician", site))
    body = client.get(POINTS).json()
    assert [row["code"] for row in body["results"]] == ["VIB-1"]
    assert body["results"][0]["last_status"] == ""
    assert client.get(f"{POINTS}?asset={other_machine.pk}").json()["results"] == []
    assert client.get(f"{POINTS}{here.pk}/").status_code == 200


def test_technician_records_but_cannot_edit_points(
    api_client, make_point, technician_user, machine, vibration
):
    point = make_point()
    client = as_user(api_client, technician_user)
    response = client.post(f"{POINTS}{point.pk}/measurements/", {"value": "8.2"}, format="json")
    assert response.status_code == 201, response.content
    assert response.json()["status"] == "ALARM"
    assert client.patch(f"{POINTS}{point.pk}/", {"name": "X"}, format="json").status_code == 403
    created = client.post(
        POINTS,
        {
            "asset": str(machine.pk),
            "code": "T1",
            "name": "Température",
            "measure_type": str(vibration.pk),
        },
        format="json",
    )
    assert created.status_code == 403
    listing = client.get(f"{POINTS}{point.pk}/measurements/").json()
    assert [row["value"] for row in listing["results"]] == ["8.2000"]


def test_manager_creates_point_and_bad_thresholds_are_refused(
    api_client, manager_user, machine, vibration
):
    client = as_user(api_client, manager_user)
    base = {
        "asset": str(machine.pk),
        "code": "t1",
        "name": "Température",
        "measure_type": str(vibration.pk),
    }
    bad = client.post(POINTS, {**base, "warning_high": "80", "alarm_high": "70"}, format="json")
    assert bad.status_code == 400
    assert "alarm_high" in bad.json()["errors"]
    good = client.post(POINTS, {**base, "warning_high": "70", "alarm_high": "80"}, format="json")
    assert good.status_code == 201, good.content
    assert good.json()["code"] == "T1"


def test_series_endpoint(api_client, make_point, technician_user):
    point = make_point()
    start = timezone.now() - timedelta(days=3)
    Measurement.objects.bulk_create(
        [
            Measurement(
                point=point,
                value=index,
                measured_at=start + timedelta(hours=index),
                status="NORMAL",
            )
            for index in range(48)
        ]
    )
    body = as_user(api_client, technician_user).get(f"{POINTS}{point.pk}/series/").json()
    assert body["bucket"] == "day"
    assert body["thresholds"]["alarm_high"] == "7.1000"
    assert len(body["points"]) in (2, 3)


def test_round_endpoint(api_client, make_point, technician_user, site):
    first, second = make_point("VIB-1"), make_point("VIB-2")
    response = as_user(api_client, technician_user).post(
        "/api/v1/measurements/round/",
        {
            "site": str(site.pk),
            "rows": [
                {"point": str(first.pk), "value": "2"},
                {"point": str(second.pk), "value": "3,5"},
            ],
        },
        format="json",
    )
    assert response.status_code == 201, response.content
    assert response.json()["created"] == 2
    assert Measurement.objects.filter(source="ROUND").count() == 2


def test_import_endpoint(api_client, make_point, technician_user, site, machine):
    make_point("VIB-1")
    content = f"{machine.code};VIB-1;2,5;2026-01-10 08:00\n{machine.code};NOPE;1;2026-01-10 09:00\n"
    response = as_user(api_client, technician_user).post(
        "/api/v1/measurements/import/",
        {"site": str(site.pk), "file": SimpleUploadedFile("releves.csv", content.encode())},
        format="multipart",
    )
    assert response.status_code == 200, response.content
    assert response.json()["created"] == 1
    assert response.json()["errors"][0]["line"] == 2


def test_alert_workflow_endpoints(api_client, make_point, technician_user, manager_user):
    point = make_point()
    as_user(api_client, technician_user).post(
        f"{POINTS}{point.pk}/measurements/", {"value": "8"}, format="json"
    )
    alert = MeasurementAlert.objects.get()
    technician = as_user(api_client, technician_user)
    rows = technician.get("/api/v1/measurement-alerts/?status=OPEN").json()["results"]
    assert [row["id"] for row in rows] == [str(alert.pk)]
    assert rows[0]["asset_code"] == point.asset.code
    assert technician.post(f"/api/v1/measurement-alerts/{alert.pk}/acknowledge/").status_code == 403
    manager = as_user(api_client, manager_user)
    assert (
        manager.post(f"/api/v1/measurement-alerts/{alert.pk}/acknowledge/").json()["status"]
        == "ACKNOWLEDGED"
    )
    assert (
        manager.post(
            f"/api/v1/measurement-alerts/{alert.pk}/close/", {"comment": ""}, format="json"
        ).status_code
        == 400
    )
    closed = manager.post(
        f"/api/v1/measurement-alerts/{alert.pk}/close/", {"comment": "Fait"}, format="json"
    )
    assert closed.json()["status"] == "CLOSED"
