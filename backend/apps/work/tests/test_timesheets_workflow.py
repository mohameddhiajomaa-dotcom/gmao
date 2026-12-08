"""Lot 24.2 (E79) : soumission, validation, refus, réouverture ; verrouillage des pointages."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import PermissionDenied
from django.core.management import call_command
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.work.models import TimeEntry
from apps.work.services import labor, timesheets

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


def last_monday():
    today = timezone.localdate()
    return today - timedelta(days=today.weekday() + 7)


@pytest.fixture
def started_order(make_wo, move, manager_user):
    work_order = make_wo()
    return move(work_order, manager_user, "APPROVED", "PLANNED", "IN_PROGRESS")


def pointing(work_order, person, day, hours=4):
    start = datetime.combine(day, time(8), tzinfo=TUNIS)
    return TimeEntry.objects.create(
        work_order=work_order,
        employee=person,
        started_at=start,
        ended_at=start + timedelta(hours=hours),
        hours=Decimal(hours),
    )


def test_submit_rules(technician, technician_user, started_order, day_shifts):
    monday = last_monday()
    sheet = timesheets.sheet_for(technician, monday, create=True)
    with pytest.raises(BusinessRuleError) as early:
        timesheets.submit(sheet, actor=technician_user, today=monday + timedelta(days=3))
    assert early.value.code == "too_early"
    TimeEntry.objects.create(
        work_order=started_order, employee=technician, started_at=timezone.now()
    )
    with pytest.raises(BusinessRuleError) as running:
        timesheets.submit(sheet, actor=technician_user)
    assert running.value.code == "timer_running"


def test_lock_validate_reject_reopen(
    technician,
    technician_user,
    team_leader_user,
    manager_user,
    started_order,
    day_shifts,
    other_technician_user,
):
    monday = last_monday()
    entry = pointing(started_order, technician, monday)
    sheet = timesheets.sheet_for(technician, monday, create=True)
    with pytest.raises(PermissionDenied):
        timesheets.submit(sheet, actor=other_technician_user)
    timesheets.submit(sheet, actor=technician_user)
    assert (sheet.status, sheet.total_hours) == ("SUBMITTED", Decimal("4.00"))
    day = datetime.combine(monday + timedelta(days=1), time(9), tzinfo=TUNIS)
    with pytest.raises(BusinessRuleError) as locked:
        labor.add_time_entry(
            started_order, user=technician_user, employee=technician, started_at=day, hours=2
        )
    assert locked.value.code == "week_locked"
    for action in (
        lambda: labor.update_time_entry(entry, user=technician_user, hours=Decimal(5)),
        lambda: labor.delete_time_entry(entry, user=technician_user),
    ):
        with pytest.raises(BusinessRuleError):
            action()
    with pytest.raises(PermissionDenied):
        timesheets.validate(sheet, actor=technician_user)
    timesheets.reject(sheet, actor=team_leader_user, comment="Lundi : 4 h sur l'OT, pas 8")
    assert sheet.status == "REJECTED" and sheet.validated_by == team_leader_user
    labor.add_time_entry(
        started_order, user=technician_user, employee=technician, started_at=day, hours=2
    )
    timesheets.submit(sheet, actor=technician_user)
    assert sheet.total_hours == Decimal("6.00") and sheet.comment == ""
    timesheets.validate(sheet, actor=team_leader_user)
    assert sheet.status == "VALIDATED"
    call_command("revalue_labor_costs")
    with pytest.raises(PermissionDenied):
        timesheets.reopen(sheet, actor=team_leader_user)
    timesheets.reopen(sheet, actor=manager_user)
    assert sheet.status == "DRAFT"
    labor.delete_time_entry(entry, user=technician_user)


def test_leader_of_another_team_cannot_decide(
    make_member, site, technician, technician_user, day_shifts, make_employee
):
    from apps.people.models import Team
    from apps.people.services import teams

    other_leader_user = make_member("team_leader", site)
    other_leader = make_employee("M0050", "Ali", "Gharbi", user=other_leader_user)
    teams.save_team(Team(site=site, code="EQ-ELE", name="Électricité", leader=other_leader))
    sheet = timesheets.sheet_for(technician, last_monday(), create=True)
    timesheets.submit(sheet, actor=technician_user)
    with pytest.raises(PermissionDenied):
        timesheets.validate(sheet, actor=other_leader_user)
