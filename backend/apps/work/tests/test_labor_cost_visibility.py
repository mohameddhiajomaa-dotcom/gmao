"""Bloc 2.1 (E56) : montants de main-d'œuvre réservés à `work.view_labor_cost`."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.people.services import rates
from apps.work.models import BaseState, WorkOrderAssignment
from apps.work.services import labor

pytestmark = pytest.mark.django_db
S = BaseState
URL = "/api/v1/work-orders/"


@pytest.fixture
def costed(make_wo, manager_user, move, technician, trades, mec_rates):
    """OT en cours : 2 h du technicien au taux individuel 26,800, besoin nommé de 2 h."""
    rates.add_employee_rate(
        technician,
        hourly_cost=Decimal("26.800"),
        valid_from=timezone.localdate() - timedelta(days=30),
    )
    work_order = move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)
    WorkOrderAssignment.objects.create(
        work_order=work_order, trade=trades["MEC"], employee=technician, planned_hours=2
    )
    labor.add_time_entry(
        work_order,
        user=manager_user,
        employee=technician,
        started_at=timezone.now() - timedelta(hours=3),
        hours=Decimal("2"),
    )
    work_order.refresh_from_db()
    return work_order


def bodies(api_client, user, work_order):
    api_client.force_authenticate(user)
    detail = api_client.get(f"{URL}{work_order.id}/").json()
    listed = api_client.get(URL).json()["results"][0]
    costs = api_client.get(f"{URL}{work_order.id}/costs/").json()
    assignment = api_client.get(f"{URL}{work_order.id}/assignments/").json()
    entry = api_client.get(f"{URL}{work_order.id}/time-entries/").json()
    export = api_client.get(f"{URL}export/", {"file_format": "csv"})
    return detail, listed, costs, assignment, entry, export.content.decode("utf-8-sig")


def rows(payload):
    return payload["results"] if isinstance(payload, dict) else payload


@pytest.mark.parametrize("role", ["technician", "team_leader", "planner", "storekeeper"])
def test_labor_amounts_are_hidden(api_client, make_member, site, costed, role):
    user = make_member(role, site)
    detail, listed, costs, assignment, entry, export = bodies(api_client, user, costed)
    for order in (detail, listed):
        assert (order["labor_cost"], order["estimated_cost"], order["total_cost"]) == (
            None,
            None,
            None,
        )
        assert order["labor_cost_visible"] is False
        assert order["parts_cost"] is not None
    assert (costs["actual"]["labor"], costs["actual"]["total"]) == (None, None)
    assert (costs["planned"]["labor"], costs["planned"]["total"]) == (None, None)
    assert costs["actual"]["parts"] is not None and costs["labor_cost_visible"] is False
    assert rows(assignment)[0]["planned_cost"] is None
    line = rows(entry)[0]
    assert (line["hourly_rate"], line["cost"], line["hours"]) == (None, None, "2.00")
    assert line["rate_basis"] == "INDIVIDUAL"
    assert "53.600" not in export and "53,600" not in export


@pytest.mark.parametrize("role", ["maintenance_manager", "management", "admin"])
def test_labor_amounts_are_shown(api_client, make_member, costed, role):
    detail, listed, costs, assignment, entry, export = bodies(api_client, make_member(role), costed)
    assert (detail["labor_cost"], detail["labor_cost_visible"]) == ("53.600", True)
    assert listed["total_cost"] == "53.600"
    assert costs["actual"]["labor"] == "53.600"
    assert rows(assignment)[0]["planned_cost"] == "53.600"
    assert rows(entry)[0]["cost"] == "53.600"
    assert "53.600" in export


def test_the_management_role_holds_the_permission(make_member):
    from apps.core.rbac import has_perm_somewhere

    assert has_perm_somewhere(make_member("management"), "work.view_labor_cost")
