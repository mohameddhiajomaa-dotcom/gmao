"""Lot 27.1 (E82) : modèles de la surveillance, unicités et droits des rôles."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.rbac import has_site_perm
from apps.monitoring.models import Measurement, MeasurementAlert, MeasurementPoint
from apps.monitoring.services import points

pytestmark = pytest.mark.django_db


def test_point_code_unique_per_machine(make_point, other_machine):
    make_point("VIB-1")
    with pytest.raises(ValidationError) as error:
        make_point("VIB-1")
    assert "code" in error.value.message_dict
    assert make_point("VIB-1", asset=other_machine).code == "VIB-1"


def test_external_tag_unique_in_organisation(make_point, other_machine):
    make_point("VIB-1", external_tag="PLC1.VIB")
    with pytest.raises(ValidationError) as error:
        make_point("VIB-2", asset=other_machine, external_tag="PLC1.VIB")
    assert "external_tag" in error.value.message_dict


def test_thresholds_must_be_ordered(make_point):
    with pytest.raises(ValidationError) as error:
        make_point(warning_high=Decimal("8"), alarm_high=Decimal("7"))
    assert "alarm_high" in error.value.message_dict


def test_point_site_is_the_machine_site(make_point, machine):
    point = make_point()
    assert (point.site_id, point.organisation_id) == (machine.site_id, machine.site.organisation_id)


def test_one_open_alert_per_point(make_point):
    point = make_point()
    base = {
        "organisation_id": point.organisation_id,
        "site_id": point.site_id,
        "point": point,
        "level": "WARNING",
        "raised_at": timezone.now(),
        "raised_value": Decimal(5),
        "peak_value": Decimal(5),
        "last_value": Decimal(5),
    }
    MeasurementAlert.objects.create(**base)
    with pytest.raises(IntegrityError), transaction.atomic():
        MeasurementAlert.objects.create(**base)
    MeasurementAlert.objects.update(status="CLOSED")
    MeasurementAlert.objects.create(**base)


def test_measurement_unique_per_instant(make_point):
    point = make_point()
    moment = timezone.now() - timedelta(hours=1)
    Measurement.objects.create(point=point, value=1, measured_at=moment, status="NORMAL")
    with pytest.raises(IntegrityError), transaction.atomic():
        Measurement.objects.create(point=point, value=2, measured_at=moment, status="NORMAL")


def test_roles_receive_monitoring_permissions(make_member, site):
    technician = make_member("technician", site)
    manager = make_member("maintenance_manager")
    assert has_site_perm(technician, "monitoring.add_measurement", site.pk)
    assert has_site_perm(technician, "monitoring.view_measurementpoint", site.pk)
    assert not has_site_perm(technician, "monitoring.change_measurementpoint", site.pk)
    assert has_site_perm(manager, "monitoring.change_measurementpoint", site.pk)
    assert has_site_perm(manager, "monitoring.change_measurementalert", site.pk)
    assert has_site_perm(make_member("management"), "monitoring.view_measurementalert", site.pk)


def test_status_from_thresholds(make_point):
    point = make_point(warning_low=Decimal(1), alarm_low=Decimal("0.5"))
    assert [
        points.status_for(point, Decimal(v))
        for v in ("0.4", "0.5", "0.9", "1", "4.5", "4.6", "7.1", "7.2")
    ] == [
        "ALARM",
        "WARNING",
        "WARNING",
        "NORMAL",
        "NORMAL",
        "WARNING",
        "WARNING",
        "ALARM",
    ]
    assert MeasurementPoint.objects.count() == 1
