"""Gammes de maintenance (lot 16.1)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_perm_somewhere
from apps.preventive.models import JobPlan
from apps.preventive.services import job_plans

pytestmark = pytest.mark.django_db


def tasks(trades):
    return [
        {
            "description": "Contrôler les niveaux d'huile",
            "duration_hours": Decimal("0.5"),
            "trade": trades["MEC"],
        },
        {
            "description": "Mesurer la pression",
            "duration_hours": Decimal("1.0"),
            "result_type": "MEASURE",
            "expected_min": Decimal(180),
            "expected_max": Decimal(210),
        },
    ]


@pytest.fixture
def gamme(org, trades):
    return job_plans.save_job_plan(
        JobPlan(organisation=org, code="GM-PRS-01", name="Visite presse"),
        tasks=tasks(trades),
        parts=[],
        skills=[],
    )


def test_code_unique_and_hours_from_tasks(org, gamme, trades):
    assert gamme.estimated_hours == Decimal("1.5")
    assert [task.sequence for task in gamme.tasks.all()] == [1, 2]
    with pytest.raises(ValidationError) as error:
        job_plans.save_job_plan(
            JobPlan(organisation=org, code="gm-prs-01", name="Doublon"),
            tasks=[],
            parts=[],
            skills=[],
        )
    assert "code" in error.value.message_dict


def test_lines_are_replaced(gamme, trades):
    job_plans.save_job_plan(gamme, tasks=tasks(trades)[:1], parts=[], skills=[])
    assert gamme.tasks.count() == 1
    assert gamme.estimated_hours == Decimal("0.5")


def test_obsolete_is_frozen(gamme, trades):
    job_plans.activate(gamme)
    job_plans.make_obsolete(gamme)
    with pytest.raises(BusinessRuleError):
        job_plans.save_job_plan(gamme, tasks=[], parts=[], skills=[])


def test_measure_needs_consistent_bounds(org, trades):
    bad = [
        {
            "description": "Mesure",
            "result_type": "MEASURE",
            "expected_min": Decimal(5),
            "expected_max": Decimal(2),
        }
    ]
    with pytest.raises(ValidationError) as error:
        job_plans.save_job_plan(
            JobPlan(organisation=org, code="G2", name="G"), tasks=bad, parts=[], skills=[]
        )
    assert "tasks" in error.value.message_dict


def test_roles(make_member, site):
    assert has_perm_somewhere(make_member("planner"), "preventive.add_pmplan")
    assert has_perm_somewhere(make_member("maintenance_manager", site), "preventive.change_jobplan")
    assert has_perm_somewhere(make_member("technician", site), "preventive.view_pmplan")
    assert not has_perm_somewhere(make_member("technician", site), "preventive.add_jobplan")
