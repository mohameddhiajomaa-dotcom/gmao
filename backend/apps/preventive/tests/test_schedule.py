"""Plans préventifs et calcul des échéances (lot 16.1)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.assets.models import Meter
from apps.assets.services import meters
from apps.core.models import LookupValue
from apps.preventive.models import JobPlan, PMPlan, PMTrigger
from apps.preventive.services import job_plans, plans, schedule

pytestmark = pytest.mark.django_db


def time_trigger(value, unit, mode="FIXED", anchor=date(2026, 1, 31)):
    return PMTrigger(
        trigger_type="TIME",
        interval_value=value,
        interval_unit=unit,
        schedule_mode=mode,
        anchor_date=anchor,
    )


def test_fixed_monthly_keeps_the_anchor_day():
    trigger = time_trigger(1, "MONTH")
    assert schedule.next_time_due(trigger, last_completed_on=None, last_due=None) == date(
        2026, 1, 31
    )
    assert schedule.next_time_due(
        trigger, last_completed_on=None, last_due=date(2026, 1, 31)
    ) == date(2026, 2, 28)
    assert schedule.next_time_due(
        trigger, last_completed_on=None, last_due=date(2026, 2, 28)
    ) == date(2026, 3, 31)
    assert schedule.next_time_due(
        trigger, last_completed_on=None, last_due=date(2026, 3, 31)
    ) == date(2026, 4, 30)


def test_floating_counts_from_the_last_completion():
    trigger = time_trigger(6, "WEEK", mode="FLOATING", anchor=date(2026, 1, 5))
    assert schedule.next_time_due(trigger, last_completed_on=None, last_due=None) == date(
        2026, 1, 5
    )
    assert schedule.next_time_due(
        trigger, last_completed_on=date(2026, 3, 10), last_due=date(2026, 3, 1)
    ) == date(2026, 4, 21)


@pytest.fixture
def hours(machine):
    return meters.save_meter(
        Meter(asset=machine, code="H", name="Heures", meter_type="RUNNING_HOURS")
    )


def test_meter_due_value_and_estimated_date(hours):
    start = timezone.now() - timedelta(days=10)
    meters.add_reading(hours, value=Decimal(1000), read_at=start)
    meters.add_reading(hours, value=Decimal(1200), read_at=start + timedelta(days=10))
    hours.refresh_from_db()
    trigger = PMTrigger(
        trigger_type="METER",
        meter=hours,
        meter_interval=Decimal(500),
        last_meter_value=Decimal(1000),
    )
    value, estimated = schedule.meter_due(trigger)
    assert value == Decimal(1500)
    assert estimated == timezone.localdate() + timedelta(days=15)  # 300 h restantes à 20 h/jour


def test_meter_reset_rebases_the_trigger(hours):
    meters.add_reading(hours, value=Decimal(40), read_at=timezone.now() - timedelta(days=1))
    hours.refresh_from_db()
    trigger = PMTrigger(
        trigger_type="METER",
        meter=hours,
        meter_interval=Decimal(500),
        last_meter_value=Decimal(9000),
    )
    value, _estimated = schedule.meter_due(trigger)
    assert value == Decimal(500)


@pytest.fixture
def gamme(org, trades):
    plan = job_plans.save_job_plan(
        JobPlan(organisation=org, code="GM-1", name="Visite"),
        tasks=[{"description": "Contrôle", "duration_hours": Decimal(1), "trade": trades["MEC"]}],
        parts=[],
        skills=[],
    )
    return job_plans.activate(plan)


@pytest.fixture
def prev(org):
    return LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")


def test_plan_takes_the_earliest_trigger(site, machine, gamme, prev, hours):
    meters.add_reading(hours, value=Decimal(520), read_at=timezone.now() - timedelta(hours=1))
    plan = plans.save_plan(
        PMPlan(
            site=site,
            code="PM-1",
            name="Visite presse",
            job_plan=gamme,
            asset=machine,
            wo_type=prev,
        ),
        triggers=[
            {
                "trigger_type": "TIME",
                "interval_value": 3,
                "interval_unit": "MONTH",
                "anchor_date": timezone.localdate() + timedelta(days=40),
            },
            {
                "trigger_type": "METER",
                "meter": hours,
                "meter_interval": Decimal(500),
                "last_meter_value": Decimal(0),
            },
        ],
    )
    assert (
        plan.next_due_date == timezone.localdate()
    )  # 520 h : l'échéance compteur (500) est atteinte


def test_plan_validation(site, other_site, machine, gamme, prev, org):
    with pytest.raises(ValidationError) as error:
        plans.save_plan(
            PMPlan(site=site, code="PM-2", name="X", job_plan=gamme, asset=machine, wo_type=prev),
            triggers=[],
        )
    assert "triggers" in error.value.message_dict
    draft = job_plans.save_job_plan(
        JobPlan(organisation=org, code="GM-2", name="Brouillon"), tasks=[], parts=[], skills=[]
    )
    with pytest.raises(ValidationError) as error:
        plans.save_plan(
            PMPlan(site=site, code="PM-3", name="X", job_plan=draft, asset=machine, wo_type=prev),
            triggers=[
                {
                    "trigger_type": "TIME",
                    "interval_value": 1,
                    "interval_unit": "MONTH",
                    "anchor_date": date(2026, 1, 1),
                }
            ],
        )
    assert "job_plan" in error.value.message_dict
