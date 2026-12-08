"""Lot 27.1 (E82) : alertes uniques par point, aggravation, DI automatique, acquitter, clore."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.monitoring.models import MeasurementAlert
from apps.monitoring.services import alerts, measurements
from apps.work.models import WorkRequest

pytestmark = pytest.mark.django_db
D = Decimal


def ago(minutes):
    return timezone.now() - timedelta(minutes=minutes)


def test_warning_then_alarm_escalates_the_same_alert_and_creates_one_request(
    make_point, technician_user, manager_user
):
    point = make_point(alarm_action="ALERT_AND_WR")
    measurements.record(point, "5", user=technician_user, measured_at=ago(30))
    alert = MeasurementAlert.objects.get()
    assert (alert.level, alert.status, alert.work_request) == ("WARNING", "OPEN", None)
    measurements.record(point, "8", user=technician_user, measured_at=ago(20))
    measurements.record(point, "9", user=technician_user, measured_at=ago(10))
    alert.refresh_from_db()
    assert (alert.level, alert.peak_value, alert.last_value) == ("ALARM", D("9"), D("9"))
    assert alert.escalated_at is not None
    request = WorkRequest.objects.get()
    assert alert.work_request == request
    assert (request.source, request.requested_by, request.asset) == (
        "SENSOR",
        technician_user,
        point.asset,
    )
    assert MeasurementAlert.objects.count() == 1
    assert (
        Notification.objects.filter(event_type="ALERT_RAISED", recipient=manager_user).count() == 2
    )


def test_concurrent_alarms_share_one_alert(make_point, technician_user):
    point = make_point()
    measurements.record(point, "9", user=technician_user, measured_at=ago(2))
    measurements.record(point, "9.5", user=technician_user, measured_at=ago(1))
    assert MeasurementAlert.objects.count() == 1
    assert MeasurementAlert.objects.get().peak_value == D("9.5")


def test_request_only_with_alert_and_wr_and_a_requester_allowed(
    make_point, technician_user, make_custom_member, site
):
    alert_only = make_point("VIB-1")
    measurements.record(alert_only, "9", user=technician_user, measured_at=ago(5))
    assert not WorkRequest.objects.exists()
    with_request = make_point("VIB-2", alarm_action="ALERT_AND_WR")
    reader = make_custom_member(
        "monitoring.add_measurement", "monitoring.view_measurementpoint", site=site
    )
    measurements.record(with_request, "9", user=reader, measured_at=ago(5))
    alert = MeasurementAlert.objects.get(point=with_request)
    assert alert.work_request is None
    assert alert.request_note


def test_return_to_normal_is_noted_not_closed(make_point, technician_user):
    point = make_point()
    measurements.record(point, "6", user=technician_user, measured_at=ago(20))
    measurements.record(point, "2", user=technician_user, measured_at=ago(10))
    alert = MeasurementAlert.objects.get()
    assert alert.status == "OPEN" and alert.cleared_at is not None
    measurements.record(point, "6", user=technician_user, measured_at=ago(5))
    alert.refresh_from_db()
    assert alert.cleared_at is None


def test_acknowledge_then_close_with_comment(make_point, technician_user, manager_user):
    point = make_point()
    measurements.record(point, "6", user=technician_user, measured_at=ago(5))
    alert = MeasurementAlert.objects.get()
    alerts.acknowledge(alert, user=manager_user)
    assert alert.status == "ACKNOWLEDGED" and alert.acknowledged_by == manager_user
    with pytest.raises(BusinessRuleError):
        alerts.acknowledge(alert, user=manager_user)
    with pytest.raises(ValidationError):
        alerts.close(alert, user=manager_user, comment=" ")
    alerts.close(alert, user=manager_user, comment="Roulement remplacé")
    assert alert.status == "CLOSED" and alert.close_comment == "Roulement remplacé"
    measurements.record(point, "6.5", user=technician_user, measured_at=ago(1))
    assert MeasurementAlert.objects.filter(status="OPEN").count() == 1


def test_hook_called_on_open_and_escalation(make_point, technician_user):
    calls = []
    hook = lambda alert, level: calls.append(level)  # noqa: E731
    alerts.register_hook(hook)
    try:
        point = make_point()
        measurements.record(point, "5", user=technician_user, measured_at=ago(3))
        measurements.record(point, "5.5", user=technician_user, measured_at=ago(2))
        measurements.record(point, "8", user=technician_user, measured_at=ago(1))
    finally:
        alerts.unregister_hook(hook)
    assert calls == ["WARNING", "ALARM"]


def test_a_failing_hook_does_not_lose_the_measurement(make_point, technician_user):
    def broken(alert, level):
        raise RuntimeError("plan cassé")

    alerts.register_hook(broken)
    try:
        point = make_point()
        measurements.record(point, "8", user=technician_user, measured_at=ago(1))
    finally:
        alerts.unregister_hook(broken)
    point.refresh_from_db()
    assert point.last_status == "ALARM"
    assert MeasurementAlert.objects.get().level == "ALARM"


def test_late_normal_does_not_clear_a_newer_alarm(make_point, technician_user):
    point = make_point()
    measurements.record(point, "8", user=technician_user, measured_at=ago(10))
    measurements.record(point, "2", user=technician_user, measured_at=ago(30))
    alert = MeasurementAlert.objects.get()
    assert (alert.cleared_at, alert.last_value) == (None, D("8"))


def test_late_alarm_after_a_newer_normal_opens_no_alert(make_point, technician_user):
    point = make_point()
    measurements.record(point, "2", user=technician_user, measured_at=ago(5))
    measurements.record(point, "9", user=technician_user, measured_at=ago(120))
    assert not MeasurementAlert.objects.exists()
    point.refresh_from_db()
    assert point.last_status == "NORMAL"
