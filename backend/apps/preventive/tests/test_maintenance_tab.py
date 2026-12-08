"""Bloc 3.2 (E58) : outillage et priorité des actions, marge des plans, onglet machine."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import LookupValue
from apps.preventive.models import JobPlan
from apps.preventive.services import generation, job_plans, plans

from .conftest import TODAY, make_plan

pytestmark = pytest.mark.django_db


@pytest.fixture
def torque(org):
    return LookupValue.objects.get(organisation=org, domain="tool", code="CLE_DYN")


@pytest.fixture
def tooled(org, trades, torque):
    plan = job_plans.save_job_plan(
        JobPlan(organisation=org, code="GM-OUT", name="Serrage"),
        tasks=[
            {
                "description": "Resserrer les colonnes",
                "duration_hours": Decimal("0.5"),
                "trade": trades["MEC"],
                "tool": torque,
                "priority": 2,
            }
        ],
        parts=[],
        skills=[],
    )
    return job_plans.activate(plan)


def test_a_task_keeps_its_tool_and_priority(tooled, torque):
    task = tooled.tasks.get()
    assert (task.tool, task.priority) == (torque, 2)


def test_a_tool_from_another_list_is_refused(org, trades):
    gloves = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    with pytest.raises(ValidationError):
        job_plans.save_job_plan(
            JobPlan(organisation=org, code="GM-BAD", name="Mauvais outil"),
            tasks=[{"description": "Serrer", "tool": gloves}],
            parts=[],
            skills=[],
        )


def test_generated_orders_carry_the_tools(site, machine, tooled, prev, torque):
    plan = make_plan(site, machine, tooled, prev, code="PM-OUT")
    work_order = generation.generate_now(plan, user=None)
    assert [row.tool for row in work_order.tools.all()] == [torque]


def test_the_margin_must_stay_below_the_periodicity(site, machine, gamme, prev):
    plan = make_plan(site, machine, gamme, prev)
    plans.set_opportunity(plan, days=2, meter=None)
    plan.refresh_from_db()
    assert plan.opportunity_days == 2
    with pytest.raises(ValidationError):
        plans.set_opportunity(plan, days=30, meter=None)


def test_the_machine_tab_lists_machine_and_component_plans(
    api_client, technician_user, site, machine, component, gamme, tooled, prev
):
    make_plan(site, machine, gamme, prev, code="PM-PRS")
    make_plan(site, component, tooled, prev, code="PM-MOT")
    api_client.force_authenticate(technician_user)
    body = api_client.get(f"/api/v1/assets/{machine.id}/maintenance/").json()
    assert [row["code"] for row in body["plans"]] == ["PM-MOT", "PM-PRS"]
    assert body["can_edit"] is False
    motor = body["plans"][0]
    assert motor["target_code"] == component.code
    assert (motor["periodicity"], motor["periodicity_days"]) == ("Tous les 1 mois", 30)
    assert motor["next_due_date"] == TODAY.isoformat()
    assert motor["tasks"][0] == {
        "sequence": 1,
        "description": "Resserrer les colonnes",
        "trade_name": "Mécanique",
        "tool_label": "Clé dynamométrique",
        "duration_hours": "0.50",
        "headcount": 1,
        "priority": 2,
    }


def test_the_margin_endpoint(api_client, planner_user, technician_user, site, machine, gamme, prev):
    plan = make_plan(site, machine, gamme, prev)
    url = f"/api/v1/pm-plans/{plan.id}/opportunity/"
    api_client.force_authenticate(technician_user)
    assert api_client.patch(url, {"opportunity_days": 2}, format="json").status_code == 403
    api_client.force_authenticate(planner_user)
    response = api_client.patch(url, {"opportunity_days": 2}, format="json")
    assert response.status_code == 200 and response.json()["opportunity_days"] == 2
    response = api_client.patch(url, {"opportunity_days": 31}, format="json")
    assert response.status_code == 400


def test_the_machine_tab_lists_the_job_plan_parts(
    api_client, technician_user, site, machine, gamme, prev, motor
):
    """Bloc 6.2 : la colonne « Pièces de rechange » vient du kit de la gamme."""
    make_plan(site, machine, gamme, prev, code="PM-PRS")
    api_client.force_authenticate(technician_user)
    body = api_client.get(f"/api/v1/assets/{machine.id}/maintenance/").json()
    assert body["plans"][0]["parts"] == [
        {
            "item_code": motor.code,
            "item_name": motor.name,
            "quantity": "1.000",
            "unit": motor.stock_unit.code,
        }
    ]
