"""Lot 27.1 (E82) : widget « Alertes ouvertes »."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.analytics.widgets import ROLE_DEFAULTS
from apps.monitoring.services import measurements
from apps.monitoring.tests.conftest import *  # noqa: F403

pytestmark = pytest.mark.django_db


def test_open_alerts_widget(
    api_client, make_point, technician_user, manager_user, make_member, other_site
):
    warning = make_point("VIB-1")
    alarm = make_point("VIB-2")
    moment = timezone.now() - timedelta(minutes=5)
    measurements.record(warning, "5", user=technician_user, measured_at=moment)
    measurements.record(alarm, "9", user=technician_user, measured_at=moment)
    api_client.force_authenticate(manager_user)
    body = api_client.get("/api/v1/dashboard/widgets/open_alerts/").json()
    assert [row["title"] for row in body["items"]] == ["Vibration palier moteur"] * 2
    assert [row["state"] for row in body["items"]] == ["ALARM", "WARNING"]
    assert body["items"][0]["kind"] == "measurement_alert"
    values = {value["key"]: value["value"] for value in body["values"]}
    assert values == {"alarm": 1, "warning": 1, "acknowledged": 0}
    api_client.force_authenticate(make_member("technician", other_site))
    assert api_client.get("/api/v1/dashboard/widgets/open_alerts/").json()["items"] == []


def test_role_defaults_include_open_alerts():
    for role in ("maintenance_manager", "planner", "team_leader"):
        assert "open_alerts" in ROLE_DEFAULTS[role]


def test_machine_health_widget(api_client, machine, make_point, manager_user):
    from apps.assets.models import Asset
    from apps.monitoring.models import Measurement, MeasurementPoint

    Asset.objects.filter(pk=machine.pk).update(criticality="A")
    point = make_point()
    moment = timezone.now() - timedelta(hours=1)
    MeasurementPoint.objects.filter(pk=point.pk).update(
        last_status="ALARM", last_measured_at=moment
    )
    Measurement.objects.create(point=point, value=9, measured_at=moment, status="ALARM")
    api_client.force_authenticate(manager_user)
    body = api_client.get("/api/v1/dashboard/widgets/machine_health/").json()
    [item] = body["items"]
    assert (item["kind"], item["code"]) == ("asset", "PR-400")
    assert item["state"] in ("CRITICAL", "WATCH")
    assert {value["key"] for value in body["values"]} == {"critical", "watch", "good"}


def test_role_defaults_include_machine_health():
    for role in ("maintenance_manager", "planner", "management"):
        assert "machine_health" in ROLE_DEFAULTS[role]


def test_predictive_widget_lists_anomalies_and_short_rul(
    api_client, machine, other_machine, make_point, manager_user
):
    from decimal import Decimal

    from apps.monitoring.services import predictive
    from apps.monitoring.tests.test_predictive import drift, fill

    drifting = make_point("VIB-1")
    fill(drifting, [2.4] * 120 + drift(), noise=0.25, seed=2)
    heating = make_point(
        "TEMP-1", asset=other_machine, warning_high=Decimal("90"), alarm_high=Decimal("100")
    )
    fill(heating, [60 + i for i in range(21)], noise=0.3)
    calm = make_point("PRESS-1")
    fill(calm, [2.4] * 150, noise=0.25)
    predictive.run_machines([machine, other_machine])
    api_client.force_authenticate(manager_user)
    body = api_client.get("/api/v1/dashboard/widgets/predictive/").json()
    # La vibration qui dérive atteint son seuil en quelques jours, la température en ≈ 20 jours.
    assert [item["code"] for item in body["items"]] == [machine.code, other_machine.code]
    assert [item["state"] for item in body["items"]] == ["RUL", "RUL"]
    assert "VIB-1" in body["items"][0]["detail"]
    assert "TEMP-1" in body["items"][1]["detail"]
    values = {value["key"]: value["value"] for value in body["values"]}
    assert values == {"anomalies": 1, "short_rul": 2}


def test_role_defaults_include_predictive():
    for role in ("maintenance_manager", "planner"):
        assert "predictive" in ROLE_DEFAULTS[role]
