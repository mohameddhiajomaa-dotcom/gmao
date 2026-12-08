"""Lot 27.2 (E82) : plan préventif conditionnel, déclenché par une alerte de mesure."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import LookupValue
from apps.monitoring.services import measurements
from apps.preventive.services import forecast, generation, schedule
from apps.preventive.tests.conftest import make_plan
from apps.work.models import WorkOrder

pytestmark = pytest.mark.django_db


@pytest.fixture
def pcond(org):
    return LookupValue.objects.get(organisation=org, domain="wo_type", code="PCOND")


def condition(point, level="ALARM"):
    return [{"trigger_type": "CONDITION", "measurement_point": point, "condition_level": level}]


def ago(minutes):
    return timezone.now() - timedelta(minutes=minutes)


def test_condition_trigger_needs_point_and_level(site, machine, gamme, pcond, make_point):
    point = make_point()
    with pytest.raises(ValidationError) as error:
        make_plan(site, machine, gamme, pcond, triggers=[{"trigger_type": "CONDITION"}])
    assert "triggers" in error.value.message_dict
    with pytest.raises(ValidationError):
        make_plan(site, machine, gamme, pcond, triggers=condition(point, level="X"))
    plan = make_plan(site, machine, gamme, pcond, triggers=condition(point))
    trigger = plan.triggers.get()
    assert (trigger.trigger_type, trigger.measurement_point, trigger.condition_level) == (
        "CONDITION",
        point,
        "ALARM",
    )
    assert plan.next_due_date is None


def test_condition_needs_a_conditional_work_type(site, machine, gamme, prev, make_point):
    with pytest.raises(ValidationError) as error:
        make_plan(site, machine, gamme, prev, triggers=condition(make_point()))
    assert "wo_type" in error.value.message_dict


def test_alarm_generates_a_condition_order_once(
    site, machine, gamme, pcond, make_point, technician_user
):
    point = make_point()
    plan = make_plan(site, machine, gamme, pcond, triggers=condition(point))
    measurements.record(point, "5", user=technician_user, measured_at=ago(30))
    assert not WorkOrder.objects.filter(pm_plan=plan).exists()
    measurements.record(point, "8", user=technician_user, measured_at=ago(20))
    [order] = WorkOrder.objects.filter(pm_plan=plan)
    assert order.wo_type == pcond
    assert order.pm_due_date == timezone.localdate()
    from apps.monitoring.models import MeasurementAlert
    from apps.monitoring.services import alerts

    alerts.close(MeasurementAlert.objects.get(), user=technician_user, comment="Vu")
    measurements.record(point, "9", user=technician_user, measured_at=ago(10))
    assert WorkOrder.objects.filter(pm_plan=plan).count() == 1  # OT encore ouvert


def test_warning_level_plan_starts_on_warning(
    site, machine, gamme, pcond, make_point, technician_user
):
    point = make_point()
    plan = make_plan(site, machine, gamme, pcond, triggers=condition(point, level="WARNING"))
    measurements.record(point, "5", user=technician_user, measured_at=ago(5))
    assert WorkOrder.objects.filter(pm_plan=plan).count() == 1


def test_nightly_generation_forecast_and_opportunity_ignore_condition(
    site, machine, gamme, pcond, make_point
):
    plan = make_plan(site, machine, gamme, pcond, triggers=condition(make_point()))
    assert generation.generate_due(timezone.localdate() + timedelta(days=400)) == []
    assert schedule.next_due(plan) is None
    today = timezone.localdate()
    assert forecast.project(plan, after=today, until=today + timedelta(days=365)) == []
    from apps.preventive.models import PMPlan

    rows = forecast.forecast(PMPlan.objects.filter(pk=plan.pk), start=today)
    assert rows is not None
