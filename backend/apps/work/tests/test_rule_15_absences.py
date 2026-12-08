"""Règle 15 : une absence déclarée recalcule la capacité et signale les OT déjà planifiés sur
la période, à réaffecter (lot 13.1). Heures supplémentaires approuvées."""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from apps.core.models import EventType, Notification
from apps.people.models import (
    Absence,
    CalendarAssignment,
    Overtime,
    ShiftType,
    WorkCalendar,
)
from apps.people.services import absences, availability, calendars
from apps.work.models import WorkOrder, WorkOrderAssignment
from apps.work.services import labor

pytestmark = pytest.mark.django_db

TUNIS = ZoneInfo("Africa/Tunis")


def at(day: date, hour: int = 0) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=TUNIS)


@pytest.fixture
def planned(make_wo, technician, trades, manager_user):
    def make(day=date(2026, 11, 20), start=8, end=12, **fields):
        work_order = make_wo(**fields)
        assignment, _warnings = labor.save_assignment(
            WorkOrderAssignment(
                work_order=work_order,
                trade=trades["MEC"],
                employee=technician,
                planned_hours=Decimal(end - start) if start is not None else Decimal(4),
                scheduled_start=at(day, start) if start is not None else None,
                scheduled_end=at(day, end) if start is not None else None,
            ),
            user=manager_user,
        )
        return assignment

    return make


@pytest.fixture
def declare(manager_user, django_capture_on_commit_callbacks):
    def make(employee, start, end, *, actor=None, absence_type="LEAVE"):
        with django_capture_on_commit_callbacks(execute=True):
            return absences.save_absence(
                Absence(employee=employee, starts_at=start, ends_at=end, absence_type=absence_type),
                actor=actor or manager_user,
            )

    return make


def test_rule_15_absence_flags_planned_assignments_and_notifies_planners(
    planned, declare, technician, make_member, site, other_site
):
    assignment = planned()
    local_planner = make_member("planner", site)
    far_planner = make_member("planner", other_site)
    _absence, touched = declare(technician, at(date(2026, 11, 19)), at(date(2026, 11, 22)))
    assignment.refresh_from_db()
    assert assignment.to_reassign is True
    assert assignment.to_reassign_reason == "Absence du 19/11 au 21/11"
    assert [row.pk for row in touched] == [assignment.pk]
    notified = Notification.objects.filter(event_type=EventType.ABSENCE_REASSIGN)
    assert notified.filter(recipient=local_planner).count() == 1
    assert not notified.filter(recipient=far_planner).exists()


def test_rule_15_closed_cancelled_or_unscheduled_are_left_alone(planned, declare, technician):
    closed = planned()
    WorkOrder.objects.filter(pk=closed.work_order_id).update(base_state="CLOSED")
    cancelled = planned()
    WorkOrder.objects.filter(pk=cancelled.work_order_id).update(base_state="CANCELLED")
    unscheduled = planned(start=None)
    _absence, touched = declare(technician, at(date(2026, 11, 19)), at(date(2026, 11, 22)))
    assert touched == []
    assert not WorkOrderAssignment.objects.filter(to_reassign=True).exists()
    assert unscheduled.pk


def test_rule_15_removing_the_absence_clears_the_flag(
    planned, declare, technician, manager_user, django_capture_on_commit_callbacks
):
    assignment = planned()
    absence, _touched = declare(technician, at(date(2026, 11, 19)), at(date(2026, 11, 22)))
    with django_capture_on_commit_callbacks(execute=True):
        absences.delete_absence(absence, actor=manager_user)
    assignment.refresh_from_db()
    assert (assignment.to_reassign, assignment.to_reassign_reason) == (False, "")


def test_rule_15_capacity_drops_with_the_absence(site, declare, technician, team):
    calendars.save_shift_type(
        ShiftType(
            site=site,
            code="J",
            label="Journée",
            start_time=time(8),
            end_time=time(16),
            paid_hours=Decimal(8),
        )
    )
    week = calendars.save_calendar(
        WorkCalendar(site=site, name="Journée", regime="DAY", cycle_days=1, pattern=["J"])
    )
    calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=week,
            team=team,
            cycle_start=date(2026, 11, 2),
            valid_from=date(2026, 1, 1),
        )
    )
    start, end = date(2026, 11, 19), date(2026, 11, 21)
    assert availability.capacity(technician, start, end)["total"] == Decimal(24)
    declare(technician, at(start), at(date(2026, 11, 20)))
    assert availability.capacity(technician, start, end)["total"] == Decimal(16)


def test_rescheduling_clears_the_flag_and_warns_when_still_absent(
    planned, declare, technician, manager_user
):
    assignment = planned()
    declare(technician, at(date(2026, 11, 19)), at(date(2026, 11, 22)))
    assignment.refresh_from_db()
    assignment.scheduled_start = at(date(2026, 11, 25), 8)
    assignment.scheduled_end = at(date(2026, 11, 25), 12)
    assignment, warnings = labor.save_assignment(assignment, user=manager_user)
    assert assignment.to_reassign is False
    assert warnings == []
    assignment.scheduled_start = at(date(2026, 11, 20), 8)
    assignment.scheduled_end = at(date(2026, 11, 20), 12)
    assignment, warnings = labor.save_assignment(assignment, user=manager_user)
    assert "Cette personne est absente sur ce créneau." in warnings


def test_absences_cannot_overlap(declare, technician):
    declare(technician, at(date(2026, 11, 19)), at(date(2026, 11, 22)))
    with pytest.raises(ValidationError) as error:
        declare(technician, at(date(2026, 11, 21)), at(date(2026, 11, 23)))
    assert "starts_at" in error.value.message_dict


def test_team_leader_manages_only_his_team(declare, technician, other_technician, team_leader_user):
    absence, _touched = declare(
        technician, at(date(2026, 11, 19)), at(date(2026, 11, 20)), actor=team_leader_user
    )
    assert absence.pk
    with pytest.raises(PermissionDenied):
        declare(
            other_technician,
            at(date(2026, 11, 19)),
            at(date(2026, 11, 20)),
            actor=team_leader_user,
        )


def test_technician_cannot_declare(declare, technician, technician_user):
    with pytest.raises(PermissionDenied):
        declare(technician, at(date(2026, 11, 19)), at(date(2026, 11, 20)), actor=technician_user)


def overtime(employee, actor, day=date(2026, 11, 21)):
    return absences.save_overtime(
        Overtime(
            employee=employee, starts_at=at(day, 8), ends_at=at(day, 12), reason="Arrêt ligne"
        ),
        actor=actor,
    )


def test_overtime_counts_once_approved(technician, team_leader_user, manager_user):
    row = overtime(technician, team_leader_user)
    assert row.status == "PENDING"
    day = date(2026, 11, 21)
    assert availability.capacity(technician, day, day)["total"] == Decimal(0)
    absences.decide_overtime(row, actor=manager_user, approve=True)
    assert availability.capacity(technician, day, day)["total"] == Decimal(4)
    row.refresh_from_db()
    assert row.decided_by == manager_user and row.decided_at is not None


def test_overtime_decided_once(technician, manager_user):
    row = overtime(technician, manager_user)
    absences.decide_overtime(row, actor=manager_user, approve=False)
    with pytest.raises(ValidationError) as error:
        absences.decide_overtime(row, actor=manager_user, approve=True)
    assert "status" in error.value.message_dict


def test_only_approvers_decide(technician, team_leader_user):
    row = overtime(technician, team_leader_user)
    with pytest.raises(PermissionDenied):
        absences.decide_overtime(row, actor=team_leader_user, approve=True)
