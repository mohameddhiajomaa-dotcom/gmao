"""Lot 27.1 (E82) : relevés (saisie, tournée, CSV), relevés anciens, courbes."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.monitoring.models import Measurement, MeasurementAlert
from apps.monitoring.services import measurements

pytestmark = pytest.mark.django_db
D = Decimal


def test_future_measurement_refused(make_point, technician_user):
    point = make_point()
    with pytest.raises(ValidationError) as error:
        measurements.record(
            point, "2", user=technician_user, measured_at=timezone.now() + timedelta(hours=1)
        )
    assert "measured_at" in error.value.message_dict


def test_history_import_opens_no_alert_and_keeps_latest_value(make_point, technician_user):
    point = make_point()
    start = timezone.now() - timedelta(days=100)
    for day in range(100):
        value = "9" if day == 50 else "2"
        measurements.record(
            point,
            value,
            user=technician_user,
            measured_at=start + timedelta(days=day),
            source="CSV",
        )
    point.refresh_from_db()
    assert not MeasurementAlert.objects.exists()
    assert (point.last_value, point.last_status) == (D("2"), "NORMAL")
    assert Measurement.objects.filter(point=point, status="ALARM").count() == 1


def test_older_measurement_does_not_move_last_value(make_point, technician_user):
    point = make_point()
    now = timezone.now()
    measurements.record(point, "3", user=technician_user, measured_at=now - timedelta(minutes=5))
    measurements.record(point, "6", user=technician_user, measured_at=now - timedelta(hours=3))
    point.refresh_from_db()
    assert point.last_value == D("3")


def test_same_instant_twice_is_refused(make_point, technician_user):
    point = make_point()
    moment = timezone.now() - timedelta(minutes=1)
    measurements.record(point, "3", user=technician_user, measured_at=moment)
    with pytest.raises(ValidationError):
        measurements.record(point, "4", user=technician_user, measured_at=moment)


def test_round_is_all_or_nothing(make_point, technician_user, other_machine, site):
    here = make_point("VIB-1")
    there = make_point("VIB-9", asset=other_machine)
    with pytest.raises(ValidationError) as error:
        measurements.record_round(
            technician_user,
            site,
            [{"point": here, "value": "3"}, {"point": there, "value": "abc"}],
        )
    assert "rows" in error.value.message_dict
    assert not Measurement.objects.exists()
    created = measurements.record_round(technician_user, site, [{"point": here, "value": "3"}])
    assert [(row.source, row.value) for row in created] == [("ROUND", D("3"))]


def test_csv_reports_bad_lines(make_point, technician_user, site, machine):
    make_point("VIB-1")
    content = (
        "machine;point;valeur;date\n"
        f"{machine.code};VIB-1;2,5;2026-01-10 08:00\n"
        f"{machine.code};VIB-1;2,5;2026-01-10 08:00\n"
        f"{machine.code};XXX;2;2026-01-10 09:00\n"
        f"{machine.code};VIB-1;abc;2026-01-10 10:00\n"
    )
    report = measurements.import_csv(site, content, user=technician_user)
    assert (report["created"], report["skipped"]) == (1, 1)
    assert [error["line"] for error in report["errors"]] == [4, 5]


def test_series_aggregates_and_caps_points(make_point, technician_user):
    point = make_point()
    start = timezone.now() - timedelta(days=10)
    rows = [
        Measurement(
            point=point,
            value=D(index % 5),
            measured_at=start + timedelta(hours=index),
            status="NORMAL",
        )
        for index in range(240)
    ]
    Measurement.objects.bulk_create(rows)
    series = measurements.series(point, start - timedelta(hours=1), timezone.now())
    assert series["bucket"] == "day"
    assert 10 <= len(series["points"]) <= 11
    first = series["points"][0]
    assert first["min"] <= first["avg"] <= first["max"]
    hourly = measurements.series(point, start, start + timedelta(hours=30))
    assert hourly["bucket"] == "hour" and len(hourly["points"]) <= 31
