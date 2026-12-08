"""Prévisionnel 12 mois et échéancier d'un plan (lot 16.2)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.models import Meter
from apps.assets.services import meters
from apps.preventive.services import forecast, generation, plans
from apps.preventive.tests.conftest import make_plan
from apps.work.models import BaseState, WorkOrder

pytestmark = pytest.mark.django_db


def _set_state(order, state, *, ended=None):
    WorkOrder.objects.filter(pk=order.pk).update(base_state=state, actual_end=ended)


def _states(row):
    return [(o["date"], o["status"]) for o in row["occurrences"]]


def test_monthly_plan_projects_twelve_dates(site, machine, gamme, prev):
    make_plan(site, machine, gamme, prev, anchor=date(2027, 1, 15))
    result = forecast.forecast(
        [p for p in plans_of(site)], start=date(2027, 1, 1), today=date(2026, 12, 1)
    )
    assert result["months"][0] == "2027-01" and len(result["months"]) == 12
    [row] = result["rows"]
    assert [o["date"] for o in row["occurrences"]] == [
        date(2027, month, 15) for month in range(1, 13)
    ]
    assert {o["status"] for o in row["occurrences"]} == {"FORECAST"}


def plans_of(site):
    from apps.preventive.models import PMPlan

    return PMPlan.objects.filter(site=site)


def test_states_and_realisation_rate(site, machine, gamme, prev):
    plan = make_plan(site, machine, gamme, prev, anchor=date(2026, 1, 10))
    jan = generation.create_order(plan, date(2026, 1, 10))
    feb = generation.create_order(plan, date(2026, 2, 10))
    generation.create_order(plan, date(2026, 3, 10))
    _set_state(jan, BaseState.CLOSED, ended=timezone.now())
    _set_state(feb, BaseState.CANCELLED)
    result = forecast.forecast(plans_of(site), start=date(2026, 1, 1), today=date(2026, 3, 20))
    states = _states(result["rows"][0])
    assert states[:4] == [
        (date(2026, 1, 10), "DONE"),
        (date(2026, 2, 10), "SKIPPED"),
        (date(2026, 3, 10), "LATE"),
        (date(2026, 4, 10), "FORECAST"),
    ]
    assert result["rows"][0]["occurrences"][0]["work_order_code"] == jan.code
    assert result["summary"] == {"due": 3, "done": 1, "late": 1, "skipped": 1, "rate": 33.3}
    early = forecast.forecast(plans_of(site), start=date(2026, 1, 1), today=date(2026, 3, 5))
    assert _states(early["rows"][0])[2] == (date(2026, 3, 10), "PLANNED")
    assert early["summary"]["rate"] == 50.0


def test_suspended_plan_has_no_projection(site, machine, gamme, prev):
    plan = make_plan(site, machine, gamme, prev, anchor=date(2026, 1, 10))
    generation.create_order(plan, date(2026, 1, 10))
    plans.set_status(plan, "SUSPENDED")
    result = forecast.forecast(plans_of(site), start=date(2026, 1, 1), today=date(2026, 1, 5))
    assert _states(result["rows"][0]) == [(date(2026, 1, 10), "PLANNED")]


def test_meter_without_average_is_not_projected(site, machine, gamme, prev):
    hours = meters.save_meter(
        Meter(asset=machine, code="H", name="Heures", meter_type="RUNNING_HOURS")
    )
    make_plan(
        site,
        machine,
        gamme,
        prev,
        triggers=[{"trigger_type": "METER", "meter": hours, "meter_interval": Decimal(500)}],
    )
    result = forecast.forecast(plans_of(site), start=date(2026, 1, 1))
    assert result["rows"][0]["occurrences"] == []


def test_plan_schedule(site, machine, gamme, prev):
    today = timezone.localdate()
    plan = make_plan(site, machine, gamme, prev, anchor=today - timedelta(days=60))
    done = generation.create_order(plan, today - timedelta(days=60))
    _set_state(done, BaseState.CLOSED, ended=timezone.now())
    schedule = forecast.plan_schedule(plan)
    assert len(schedule["next"]) == 5
    assert schedule["next"] == sorted(schedule["next"])
    assert schedule["next"][0] > today - timedelta(days=60)
    assert [row["code"] for row in schedule["history"]] == [done.code]


def test_forecast_api_is_limited_to_the_user_sites(
    api_client, make_member, site, other_site, machine, other_machine, gamme, prev
):
    make_plan(site, machine, gamme, prev, code="PM-SFX")
    make_plan(other_site, other_machine, gamme, prev, code="PM-SOU")
    api_client.force_authenticate(make_member("technician", site))
    response = api_client.get("/api/v1/pm-plans/forecast/", {"start": "2026-01-01"})
    assert response.status_code == 200, response.json()
    assert [row["code"] for row in response.json()["rows"]] == ["PM-SFX"]
    plan_id = response.json()["rows"][0]["plan"]
    schedule = api_client.get(f"/api/v1/pm-plans/{plan_id}/schedule/")
    assert schedule.status_code == 200 and len(schedule.json()["next"]) == 5


def test_audit_131_missed_dues_collapse_into_one_late(site, machine, gamme, prev):
    make_plan(site, machine, gamme, prev, anchor=date(2026, 1, 10))
    result = forecast.forecast(plans_of(site), start=date(2026, 1, 1), today=date(2026, 6, 20))
    states = _states(result["rows"][0])
    assert states[0] == (date(2026, 1, 10), "LATE")
    assert [status for _day, status in states[1:]] == ["FORECAST"] * 6
    assert states[1][0] == date(2026, 7, 10)
    assert result["summary"]["late"] == 1


def test_audit_134_invalid_start_is_refused(api_client, make_member, site):
    api_client.force_authenticate(make_member("planner"))
    response = api_client.get("/api/v1/pm-plans/forecast/", {"start": "2026-13-45"})
    assert response.status_code == 400
