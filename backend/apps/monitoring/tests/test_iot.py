"""Lot 27.2 (E82) : relevés envoyés par les capteurs avec une clé d'API."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.services import integrations
from apps.monitoring.models import Measurement, MeasurementAlert
from apps.work.models import WorkRequest

pytestmark = pytest.mark.django_db
URL = "/api/v1/iot/measurements/"


@pytest.fixture
def key(org, admin):
    _client, raw = integrations.create_client(
        org, name="Passerelle atelier", scopes=["iot.measurements"], actor=admin
    )
    return raw


def post(api_client, raw, rows):
    return api_client.post(
        URL, {"measurements": rows}, format="json", HTTP_AUTHORIZATION=f"Api-Key {raw}"
    )


def test_iot_batch_creates_and_reports_each_row(api_client, key, make_point):
    make_point("VIB-1", external_tag="PLC1.VIB")
    moment = (timezone.now() - timedelta(minutes=10)).isoformat()
    response = post(
        api_client,
        key,
        [
            {"tag": "PLC1.VIB", "value": "2.5", "measured_at": moment},
            {"tag": "PLC1.VIB", "value": "abc", "measured_at": moment},
            {"tag": "UNKNOWN", "value": "1", "measured_at": moment},
        ],
    )
    assert response.status_code == 200, response.content
    assert [row["status"] for row in response.json()["results"]] == [
        "created",
        "invalid",
        "unknown",
    ]
    assert Measurement.objects.get().source == "API"


def test_iot_replay_is_already_received(api_client, key, make_point):
    make_point("VIB-1", external_tag="PLC1.VIB")
    row = {"tag": "PLC1.VIB", "value": "2.5", "measured_at": timezone.now().isoformat()}
    post(api_client, key, [row])
    again = post(api_client, key, [row])
    assert again.json()["results"][0]["status"] == "duplicate"
    assert Measurement.objects.count() == 1


def test_iot_unknown_tag_and_other_organisation(api_client, make_point, admin):
    from apps.core.tests.factories import OrganisationFactory

    make_point("VIB-1", external_tag="PLC1.VIB")
    other = OrganisationFactory()
    _client, raw = integrations.create_client(
        other, name="Autre", scopes=["iot.measurements"], actor=None
    )
    response = post(
        api_client,
        raw,
        [{"tag": "PLC1.VIB", "value": "1", "measured_at": timezone.now().isoformat()}],
    )
    assert response.json()["results"][0]["status"] == "unknown"
    assert not Measurement.objects.exists()


def test_iot_needs_scope(api_client, org, admin, make_point):
    _client, raw = integrations.create_client(
        org, name="ERP", scopes=["erp.labor_rates"], actor=admin
    )
    assert post(api_client, raw, []).status_code == 403
    assert api_client.post(URL, {"measurements": []}, format="json").status_code == 401


def test_iot_alarm_creates_request_in_the_key_creators_name(api_client, key, make_point, admin):
    make_point("VIB-1", external_tag="PLC1.VIB", alarm_action="ALERT_AND_WR")
    post(
        api_client,
        key,
        [{"tag": "PLC1.VIB", "value": "9", "measured_at": timezone.now().isoformat()}],
    )
    alert = MeasurementAlert.objects.get()
    assert alert.level == "ALARM"
    request = WorkRequest.objects.get()
    assert (request.requested_by, request.source) == (admin, "SENSOR")


def test_iot_batch_limit(api_client, key):
    rows = [{"tag": "X", "value": "1", "measured_at": timezone.now().isoformat()}] * 501
    assert post(api_client, key, rows).status_code == 400
