"""Widget « PM de la semaine » (lot 16.1)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.widgets import ROLE_DEFAULTS
from apps.core.models import LookupValue
from apps.preventive.models import JobPlan, PMPlan
from apps.preventive.services import generation, job_plans, plans

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/pm_this_week/"


@pytest.fixture
def generated(org, site, machine, trades):
    gamme = job_plans.activate(
        job_plans.save_job_plan(
            JobPlan(organisation=org, code="GM", name="Visite"),
            tasks=[
                {"description": "Contrôle", "duration_hours": Decimal(1), "trade": trades["MEC"]}
            ],
            parts=[],
            skills=[],
        )
    )
    prev = LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")
    today = timezone.localdate()
    for code, days in (("PM-1", 3), ("PM-2", 20)):
        plans.save_plan(
            PMPlan(
                site=site,
                code=code,
                name=f"Plan {code}",
                job_plan=gamme,
                asset=machine,
                wo_type=prev,
                lead_time_days=30,
            ),
            triggers=[
                {
                    "trigger_type": "TIME",
                    "interval_value": 1,
                    "interval_unit": "MONTH",
                    "anchor_date": today + timedelta(days=days),
                }
            ],
        )
    return generation.generate_due(today)


def test_week_preventive_orders(api_client, planner_user, generated):
    assert len(generated) == 2
    api_client.force_authenticate(planner_user)
    body = api_client.get(URL).json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "Plan PM-1"


def test_role_defaults():
    for role in ("planner", "maintenance_manager", "team_leader"):
        assert "pm_this_week" in ROLE_DEFAULTS[role]
