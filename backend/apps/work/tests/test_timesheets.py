"""Lot 24.2 (E79) : feuille de temps — semaine calculée à partir des pointages, lignes hors OT,
capacité du calendrier, dépassement et heures supplémentaires approuvées ; droits."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.core.rbac import has_perm_somewhere
from apps.people.models import Overtime
from apps.work.models import TimeEntry
from apps.work.services import timesheets

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


def last_monday():
    today = timezone.localdate()
    return today - timedelta(days=today.weekday() + 7)


def at(day, hour):
    return datetime.combine(day, time(hour), tzinfo=TUNIS)


def entry(work_order, person, day, hour, hours):
    start = at(day, hour)
    return TimeEntry.objects.create(
        work_order=work_order,
        employee=person,
        started_at=start,
        ended_at=start + timedelta(hours=hours),
        hours=Decimal(str(hours)),
    )


def test_week_summary(make_wo, technician, technician_user, day_shifts):
    monday = last_monday()
    work_order = make_wo()
    entry(work_order, technician, monday, 7, 9)
    entry(work_order, technician, monday + timedelta(days=1), 7, 6)
    sheet = timesheets.sheet_for(technician, monday, create=True)
    assert sheet.status == "DRAFT" and sheet.week_start == monday
    timesheets.save_line(
        sheet, actor=technician_user, day=monday + timedelta(days=1), kind="TRAINING", hours=2
    )
    Overtime.objects.create(
        employee=technician,
        starts_at=at(monday, 15),
        ends_at=at(monday, 15) + timedelta(minutes=30),
        status="APPROVED",
    )
    week = timesheets.week(technician, monday)
    assert (week["wo_hours"], week["other_hours"], week["total"]) == (
        Decimal("15.00"),
        Decimal("2.00"),
        Decimal("17.00"),
    )
    first, second = week["days"][0], week["days"][1]
    assert (first["total"], first["capacity"], first["excess"]) == (
        Decimal("9.00"),
        Decimal("8.00"),
        Decimal("1.00"),
    )
    assert [row["code"] for row in first["entries"]] == [work_order.code]
    assert (second["total"], second["excess"]) == (Decimal("8.00"), Decimal("0.00"))
    assert second["other"] == [
        {"id": sheet.lines.get().pk, "kind": "TRAINING", "hours": Decimal("2.00"), "comment": ""}
    ]
    assert week["capacity"] == Decimal("40.00") and len(week["days"]) == 7
    assert (week["excess"], week["approved_overtime"], week["uncovered"]) == (
        Decimal("1.00"),
        Decimal("0.50"),
        Decimal("0.50"),
    )
    assert timesheets.week_start_of(technician, monday + timedelta(days=6)) == monday


def test_rights(make_member, site, technician_user, team_leader_user, manager_user):
    assert has_perm_somewhere(technician_user, "work.fill_own_timesheet")
    assert not has_perm_somewhere(technician_user, "work.view_timesheet")
    assert has_perm_somewhere(team_leader_user, "work.validate_team_timesheet")
    assert not has_perm_somewhere(team_leader_user, "work.validate_timesheet")
    assert has_perm_somewhere(manager_user, "work.validate_timesheet")
    assert has_perm_somewhere(manager_user, "work.view_individual_indicators")
    assert has_perm_somewhere(make_member("hr", site), "work.view_timesheet")
    direction = make_member("management")
    assert not has_perm_somewhere(direction, "work.view_timesheet")
    assert not has_perm_somewhere(direction, "work.view_individual_indicators")
    assert not has_perm_somewhere(team_leader_user, "work.view_individual_indicators")
