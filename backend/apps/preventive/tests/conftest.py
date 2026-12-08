"""Fixtures du préventif : reprend celles des OT (site, machines, personnel, stock)."""

from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.models import LookupValue
from apps.inventory.services import stock

# Points de mesure (lot 27.2 : préventif conditionnel).
from apps.monitoring.tests.conftest import make_point, mm_s, vibration  # noqa: E402, F401
from apps.people.models import Skill
from apps.people.services import skills
from apps.preventive.models import JobPlan, PMPlan
from apps.preventive.services import job_plans, plans
from apps.work.tests.conftest import *  # noqa: F403

TODAY = timezone.localdate()


@pytest.fixture
def gamme(org, trades, motor, store):
    stock.receive(motor, store, Decimal(5), Decimal("100"), user=None)
    oil = skills.save_skill(Skill(organisation=org, code="HYD", name="Hydraulique"))
    plan = job_plans.save_job_plan(
        JobPlan(
            organisation=org,
            code="GM-PRS",
            name="Visite presse",
            requires_loto=True,
            safety_instructions="Consigner l'énergie hydraulique.",
        ),
        tasks=[
            {
                "description": "Contrôler le niveau d'huile",
                "duration_hours": Decimal("0.5"),
                "trade": trades["MEC"],
            },
            {
                "description": "Mesurer la pression",
                "duration_hours": Decimal(1),
                "trade": trades["MEC"],
                "result_type": "MEASURE",
                "expected_min": Decimal(180),
                "expected_max": Decimal(210),
            },
        ],
        parts=[{"item": motor, "quantity": Decimal(1)}],
        skills=[{"skill": oil, "min_level": 2}],
    )
    return job_plans.activate(plan)


@pytest.fixture
def prev(org):
    return LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")


def make_plan(site, machine, gamme, prev, *, anchor=TODAY, triggers=None, code="PM-PRS"):
    return plans.save_plan(
        PMPlan(
            site=site,
            code=code,
            name="Visite mensuelle presse",
            job_plan=gamme,
            asset=machine,
            wo_type=prev,
        ),
        triggers=triggers
        or [
            {
                "trigger_type": "TIME",
                "interval_value": 1,
                "interval_unit": "MONTH",
                "anchor_date": anchor,
            }
        ],
    )
