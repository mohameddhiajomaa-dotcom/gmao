"""Planning : déplacements contrôlés (bloc 6.2) — semaine d'échéance et changement d'équipe."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from rest_framework.exceptions import PermissionDenied

from apps.people.models import CertificationType
from apps.people.services import certifications
from apps.work.models import BaseState as S
from apps.work.models import WorkOrderScheduleChange
from apps.work.services import planning, requirements

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")
DUE = date(2026, 11, 24)  # mardi, semaine 48


def at(day, hour, minute=0):
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=TUNIS)


@pytest.fixture
def preventive(make_wo, manager_user, move, team):
    def make(**fields):
        fields.setdefault("estimated_hours", Decimal(2))
        fields.setdefault("team", team)
        order = move(make_wo(**fields), manager_user, S.APPROVED)
        order.pm_due_date = DUE
        order.save(update_fields=["pm_due_date"])
        return order

    return make


@pytest.fixture
def electric_team(site, trades):
    from apps.people.models import Team
    from apps.people.services import teams

    return teams.save_team(Team(site=site, code="EQ-ELE", name="Électricité"))


def test_inside_due_week_needs_nothing(preventive, planner_user, technician, day_shifts):
    order = preventive()
    sunday = date(2026, 11, 29)
    assignment, _warnings = planning.schedule(
        order,
        user=planner_user,
        employee=technician,
        start=at(sunday, 23, 0),
        end=at(sunday, 23, 30),
    )
    assert assignment.pk
    assert not WorkOrderScheduleChange.objects.exists()


def test_out_of_week_requires_confirmation(preventive, planner_user, technician, day_shifts):
    order = preventive()
    with pytest.raises(planning.ConfirmationRequiredError) as error:
        planning.schedule(
            order,
            user=planner_user,
            employee=technician,
            start=at(date(2026, 12, 3), 8),
            end=at(date(2026, 12, 3), 10),
        )
    checks = error.value.checks
    assert checks["out_of_week"]["gap_days"] == 9
    assert checks["out_of_week"]["week_number"] == 48
    assert checks["out_of_week"]["week_start"] == date(2026, 11, 23)
    assert checks["out_of_week"]["week_end"] == date(2026, 11, 29)
    assert checks["team_change"] is None
    assert error.value.reason_required is True
    assert checks["load"]["after"] == checks["load"]["before"] + Decimal(2)


def test_out_of_week_needs_reason(preventive, planner_user, technician, day_shifts):
    order = preventive()
    with pytest.raises(ValidationError) as error:
        planning.schedule(
            order,
            user=planner_user,
            employee=technician,
            start=at(date(2026, 12, 3), 8),
            end=at(date(2026, 12, 3), 10),
            confirm_reason="  ",
        )
    assert "confirm_reason" in error.value.message_dict


def test_out_of_week_confirmed_is_traced(preventive, planner_user, technician, day_shifts):
    order = preventive()
    assignment, _warnings = planning.schedule(
        order,
        user=planner_user,
        employee=technician,
        start=at(date(2026, 12, 3), 8),
        end=at(date(2026, 12, 3), 10),
        confirm_reason="Machine indisponible",
    )
    change = WorkOrderScheduleChange.objects.get()
    assert (change.work_order, change.assignment, change.to_employee) == (
        order,
        assignment,
        technician,
    )
    assert change.out_of_week and not change.team_changed
    assert (change.reason, change.due_date) == ("Machine indisponible", DUE)
    order.refresh_from_db()
    assert order.pm_due_date == DUE
    with pytest.raises(ValueError):
        change.save()


def test_team_leader_cannot_confirm_out_of_week(
    preventive, team_leader_user, technician, day_shifts
):
    order = preventive()
    with pytest.raises(planning.ConfirmationRequiredError) as pending:
        planning.schedule(
            order,
            user=team_leader_user,
            employee=technician,
            start=at(date(2026, 12, 3), 8),
            end=at(date(2026, 12, 3), 10),
        )
    assert pending.value.can_confirm is False
    with pytest.raises(PermissionDenied):
        planning.schedule(
            order,
            user=team_leader_user,
            employee=technician,
            start=at(date(2026, 12, 3), 8),
            end=at(date(2026, 12, 3), 10),
            confirm_reason="Machine indisponible",
        )


def test_team_change_requires_confirmation_then_moves_team(
    preventive, planner_user, technician, other_technician, electric_team, day_shifts
):
    other_technician.team = electric_team
    other_technician.save()
    order = preventive()
    assignment, _warnings = planning.schedule(
        order, user=planner_user, employee=technician, start=at(DUE, 8), end=at(DUE, 10)
    )
    with pytest.raises(planning.ConfirmationRequiredError) as error:
        planning.schedule(
            order,
            user=planner_user,
            employee=other_technician,
            start=at(DUE, 9),
            end=at(DUE, 11),
            assignment=assignment,
        )
    change = error.value.checks["team_change"]
    assert (change["from_team_name"], change["to_team_name"]) == ("Mécanique", "Électricité")
    assert error.value.checks["out_of_week"] is None
    assert error.value.reason_required is False
    planning.schedule(
        order,
        user=planner_user,
        employee=other_technician,
        start=at(DUE, 9),
        end=at(DUE, 11),
        assignment=assignment,
        confirm_reason="",
    )
    order.refresh_from_db()
    assert order.team == electric_team
    trace = WorkOrderScheduleChange.objects.get()
    assert trace.team_changed and not trace.out_of_week
    assert (trace.from_employee, trace.to_employee) == (technician, other_technician)
    assert (trace.from_start, trace.to_start) == (at(DUE, 8), at(DUE, 9))


def test_no_previous_team_no_team_change(make_wo, manager_user, move, planner_user, technician):
    order = move(make_wo(estimated_hours=Decimal(2)), manager_user, S.APPROVED)
    assert order.team is None
    planning.schedule(
        order, user=planner_user, employee=technician, start=at(DUE, 8), end=at(DUE, 10)
    )
    assert not WorkOrderScheduleChange.objects.exists()


def test_api_409_then_confirm(api_client, preventive, planner_user, technician, day_shifts):
    order = preventive()
    api_client.force_authenticate(planner_user)
    payload = {
        "work_order": str(order.pk),
        "employee": str(technician.pk),
        "start": at(date(2026, 12, 3), 8).isoformat(),
        "end": at(date(2026, 12, 3), 10).isoformat(),
    }
    refused = api_client.post("/api/v1/planning/assignments/", payload, format="json")
    assert refused.status_code == 409, refused.json()
    body = refused.json()
    assert body["confirmation"]["out_of_week"]["week_number"] == 48
    assert body["confirmation"]["reason_required"] is True
    assert body["confirmation"]["can_confirm"] is True
    done = api_client.post(
        "/api/v1/planning/assignments/",
        {**payload, "confirm_reason": "Machine indisponible"},
        format="json",
    )
    assert done.status_code == 201, done.json()
    rows = api_client.get(f"/api/v1/work-orders/{order.pk}/schedule-changes/").json()
    assert [row["reason"] for row in rows] == ["Machine indisponible"]
    assert rows[0]["out_of_week"] is True
    assert rows[0]["to_employee_name"] == "Amine Mansour"


def test_confirm_then_rule_13_override(preventive, org, planner_user, technician, day_shifts):
    order = preventive()
    certifications.default_types(org)
    b2v = CertificationType.objects.get(organisation=org, code="B2V")
    requirements.set_requirements(
        order, user=planner_user, certification_types=[b2v], skills=[], machine_qualification=False
    )
    slot = {"start": at(date(2026, 12, 3), 8), "end": at(date(2026, 12, 3), 10)}
    with pytest.raises(ValidationError) as error:
        planning.schedule(
            order,
            user=planner_user,
            employee=technician,
            confirm_reason="Machine indisponible",
            **slot,
        )
    assert "employee" in error.value.message_dict
    assert not WorkOrderScheduleChange.objects.exists()
    assignment, _warnings = planning.schedule(
        order,
        user=planner_user,
        employee=technician,
        confirm_reason="Machine indisponible",
        override_reason="Accompagné par un habilité",
        **slot,
    )
    assert assignment.check_result == "OVERRIDDEN"
    assert WorkOrderScheduleChange.objects.get().reason == "Machine indisponible"
