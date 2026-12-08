"""Planning : déposer un OT sur une personne et un créneau (lot 17.1)."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.people.models import Absence, CertificationType
from apps.people.services import certifications
from apps.work.models import BaseState as S
from apps.work.models import WorkOrderAssignment
from apps.work.services import labor, planning, requirements

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")
MONDAY = date(2026, 11, 23)


def at(hour, day=MONDAY):
    return datetime(day.year, day.month, day.day, hour, tzinfo=TUNIS)


@pytest.fixture
def order(make_wo, manager_user, move):
    return move(make_wo(estimated_hours=Decimal(3)), manager_user, S.APPROVED)


def need(order, user, trade, hours):
    return labor.save_assignment(
        WorkOrderAssignment(work_order=order, trade=trade, planned_hours=Decimal(hours)),
        user=user,
    )[0]


def test_drop_fills_the_open_row_of_the_person_trade(
    order, manager_user, planner_user, trades, technician
):
    need(order, manager_user, trades["ELE"], 2)
    mec = need(order, manager_user, trades["MEC"], 4)
    assignment, warnings = planning.schedule(
        order, user=planner_user, employee=technician, start=at(8), end=at(12)
    )
    assert assignment.pk == mec.pk
    assert (assignment.employee, assignment.scheduled_start) == (technician, at(8))
    assert warnings == []
    order.refresh_from_db()
    assert order.base_state == S.PLANNED
    assert (order.planned_start, order.planned_end) == (at(8), at(12))


def test_drop_creates_a_row_with_the_primary_trade(order, planner_user, trades, technician):
    assignment, _warnings = planning.schedule(
        order, user=planner_user, employee=technician, start=at(9), end=at(11)
    )
    assert (assignment.trade, assignment.planned_hours) == (trades["MEC"], Decimal("2.00"))


def test_move_an_event(order, planner_user, technician, other_technician):
    assignment, _warnings = planning.schedule(
        order, user=planner_user, employee=technician, start=at(8), end=at(10)
    )
    moved, _warnings = planning.schedule(
        order,
        user=planner_user,
        employee=other_technician,
        start=at(13),
        end=at(16),
        assignment=assignment,
    )
    assert (moved.pk, moved.employee, moved.planned_hours) == (
        assignment.pk,
        other_technician,
        Decimal("3.00"),
    )


def test_rule_13_blocks_then_override(order, org, planner_user, technician):
    certifications.default_types(org)
    b2v = CertificationType.objects.get(organisation=org, code="B2V")
    requirements.set_requirements(
        order, user=planner_user, certification_types=[b2v], skills=[], machine_qualification=False
    )
    with pytest.raises(ValidationError) as error:
        planning.schedule(order, user=planner_user, employee=technician, start=at(8), end=at(10))
    assert "employee" in error.value.message_dict
    assignment, warnings = planning.schedule(
        order,
        user=planner_user,
        employee=technician,
        start=at(8),
        end=at(10),
        override_reason="Accompagné par un habilité",
    )
    assert assignment.check_result == "OVERRIDDEN"
    assert warnings


def test_absence_is_a_warning(order, planner_user, technician):
    Absence.objects.create(
        employee=technician, starts_at=at(0), ends_at=at(23), absence_type="LEAVE"
    )
    _assignment, warnings = planning.schedule(
        order, user=planner_user, employee=technician, start=at(8), end=at(10)
    )
    assert any("absente" in warning for warning in warnings)


def test_closed_order_is_refused(order, manager_user, planner_user, technician, move):
    move(order, manager_user, S.CANCELLED)
    order.refresh_from_db()
    with pytest.raises(BusinessRuleError):
        planning.schedule(order, user=planner_user, employee=technician, start=at(8), end=at(10))


def test_api_drop_and_team_leader_scope(
    api_client, order, planner_user, team_leader_user, technician, team, make_wo, manager_user, move
):
    api_client.force_authenticate(planner_user)
    created = api_client.post(
        "/api/v1/planning/assignments/",
        {
            "work_order": str(order.pk),
            "employee": str(technician.pk),
            "start": at(8).isoformat(),
            "end": at(10).isoformat(),
        },
        format="json",
    )
    assert created.status_code == 201, created.json()
    assert created.json()["assignment"]["code"] == order.code
    moved = api_client.patch(
        f"/api/v1/planning/assignments/{created.json()['assignment']['id']}/",
        {"start": at(13).isoformat(), "end": at(15).isoformat()},
        format="json",
    )
    assert moved.status_code == 200, moved.json()
    other = move(make_wo(title="Hors équipe"), manager_user, S.APPROVED)
    api_client.force_authenticate(team_leader_user)  # OT sans équipe : hors de son périmètre
    refused = api_client.post(
        "/api/v1/planning/assignments/",
        {
            "work_order": str(other.pk),
            "employee": str(technician.pk),
            "start": at(8).isoformat(),
            "end": at(10).isoformat(),
        },
        format="json",
    )
    assert refused.status_code == 403
