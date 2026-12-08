"""Créneaux de travail et capacité, calculés à la lecture (lot 13.1)."""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from apps.people.models import (
    Absence,
    CalendarAssignment,
    Employee,
    Holiday,
    Overtime,
    ShiftType,
    Team,
    WorkCalendar,
)
from apps.people.services import availability, calendars, teams

pytestmark = pytest.mark.django_db

TUNIS = ZoneInfo("Africa/Tunis")
MONDAY = date(2026, 11, 2)
CYCLE_3X8 = ["M"] * 5 + ["OFF"] * 2 + ["AM"] * 5 + ["OFF"] * 2 + ["N"] * 5 + ["OFF"] * 2


def at(day: date, hour: int, minute: int = 0) -> datetime:
    return datetime.combine(day, time(hour, minute), tzinfo=TUNIS)


@pytest.fixture
def shifts(site):
    rows = {}
    for code, start, end in (("J", 8, 16), ("M", 5, 13), ("AM", 13, 21), ("N", 21, 5)):
        rows[code] = calendars.save_shift_type(
            ShiftType(
                site=site,
                code=code,
                label=code,
                start_time=time(start),
                end_time=time(end),
                paid_hours=Decimal("8"),
            )
        )
    return rows


def make_calendar(site, pattern, regime="CUSTOM"):
    return calendars.save_calendar(
        WorkCalendar(
            site=site,
            name=f"Cal {len(pattern)}",
            regime=regime,
            cycle_days=len(pattern),
            pattern=pattern,
        )
    )


def assign(calendar, *, cycle_start=MONDAY, valid_from=date(2026, 1, 1), valid_to=None, **target):
    return calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=calendar,
            cycle_start=cycle_start,
            valid_from=valid_from,
            valid_to=valid_to,
            **target,
        )
    )


@pytest.fixture
def week(site, shifts):
    return make_calendar(site, ["J", "J", "J", "J", "J", "OFF", "OFF"], regime="DAY")


@pytest.fixture
def team(site, trades):
    return teams.save_team(
        Team(site=site, code="EQ-MEC", name="Mécanique", specialty=trades["MEC"])
    )


@pytest.fixture
def tech(make_employee, team):
    return make_employee("T0001", team=team)


def total(slots):
    return sum((slot.hours for slot in slots), Decimal(0))


def test_day_calendar_gives_weekdays(week, tech):
    assign(week, team=tech.team)
    slots = availability.shifts(tech, MONDAY, date(2026, 11, 8))
    assert [slot.code for slot in slots] == ["J"] * 5
    assert slots[0].starts_at == at(MONDAY, 8) and slots[0].ends_at == at(MONDAY, 16)
    assert total(slots) == Decimal(40)


def test_night_shift_belongs_to_its_start_day(org, site, shifts, tech):
    nights = make_calendar(site, ["N"])
    assign(nights, employee=tech, cycle_start=date(2026, 12, 1), valid_from=date(2026, 12, 1))
    Holiday.objects.create(
        organisation=org, country="TN", day=date(2027, 1, 1), name="Jour de l'an"
    )
    slots = availability.shifts(tech, date(2026, 12, 31), date(2027, 1, 1))
    assert [slot.day for slot in slots] == [date(2026, 12, 31)]
    assert slots[0].ends_at == at(date(2027, 1, 1), 5)


def test_site_holiday_only_applies_to_its_site(org, site, other_site, week, tech):
    assign(week, team=tech.team)
    Holiday.objects.create(
        organisation=org, country="TN", site=other_site, day=MONDAY, name="Fête locale"
    )
    assert len(availability.shifts(tech, MONDAY, MONDAY)) == 1
    Holiday.objects.create(organisation=org, country="TN", site=site, day=MONDAY, name="Fête")
    assert availability.shifts(tech, MONDAY, MONDAY) == []


def test_partial_absence_reduces_the_shift(week, tech):
    assign(week, team=tech.team)
    Absence.objects.create(
        employee=tech, starts_at=at(MONDAY, 10), ends_at=at(MONDAY, 12), absence_type="OTHER"
    )
    slots = availability.shifts(tech, MONDAY, MONDAY)
    assert [(slot.starts_at, slot.ends_at) for slot in slots] == [
        (at(MONDAY, 8), at(MONDAY, 10)),
        (at(MONDAY, 12), at(MONDAY, 16)),
    ]
    assert total(slots) == Decimal(6)


def test_full_day_absence_removes_the_shift(week, tech):
    assign(week, team=tech.team)
    Absence.objects.create(
        employee=tech,
        starts_at=at(MONDAY, 0),
        ends_at=at(date(2026, 11, 3), 0),
        absence_type="LEAVE",
    )
    assert [slot.day for slot in availability.shifts(tech, MONDAY, date(2026, 11, 3))] == [
        date(2026, 11, 3)
    ]


def test_approved_overtime_adds_hours_pending_does_not(week, tech):
    assign(week, team=tech.team)
    saturday = date(2026, 11, 7)
    Overtime.objects.create(
        employee=tech, starts_at=at(saturday, 8), ends_at=at(saturday, 12), status="APPROVED"
    )
    Overtime.objects.create(
        employee=tech, starts_at=at(saturday, 13), ends_at=at(saturday, 15), status="PENDING"
    )
    slots = availability.shifts(tech, saturday, saturday)
    assert [(slot.code, slot.hours) for slot in slots] == [("HS", Decimal("4.00"))]


def test_three_teams_rotate_on_one_calendar(site, shifts, make_employee, trades):
    rotation = make_calendar(site, CYCLE_3X8, regime="THREE_SHIFTS")
    codes = []
    for index, offset in enumerate((0, 7, 14)):
        squad = teams.save_team(
            Team(site=site, code=f"EQ-{index}", name=f"Équipe {index}", specialty=trades["MEC"])
        )
        member = make_employee(f"R000{index}", team=squad)
        assign(rotation, team=squad, cycle_start=date.fromordinal(MONDAY.toordinal() + offset))
        codes += [slot.code for slot in availability.shifts(member, MONDAY, MONDAY)]
    assert sorted(codes) == ["AM", "M", "N"]


def test_individual_calendar_overrides_the_team_one(site, shifts, week, tech):
    assign(week, team=tech.team)
    nights = make_calendar(site, ["N"])
    assign(nights, employee=tech, valid_from=MONDAY, valid_to=date(2026, 11, 3))
    slots = availability.shifts(tech, MONDAY, date(2026, 11, 4))
    assert [slot.code for slot in slots] == ["N", "N", "J"]


def test_no_calendar_means_no_capacity(tech):
    result = availability.capacity(tech, MONDAY, date(2026, 11, 8))
    assert result["has_calendar"] is False
    assert result["total"] == Decimal(0)


def test_team_capacity_sums_active_members(week, team, make_employee):
    assign(week, team=team)
    make_employee("T0001", team=team)
    make_employee("T0002", team=team)
    make_employee("T0003", team=team, status="INACTIVE")
    result = availability.team_capacity(team, MONDAY, MONDAY)
    assert result["total"] == Decimal(16)
    assert len(result["members"]) == 2


def test_on_shift_at_night_and_sunday(site, shifts, tech, make_employee):
    nights = make_calendar(site, ["N"] * 6 + ["OFF"])
    assign(nights, team=tech.team)
    storekeeper = make_employee("S0001", team=tech.team, category="OPERATOR")
    tuesday = date(2026, 11, 3)
    present = availability.on_shift(site, at(tuesday, 2, 10))
    assert present == [tech]
    assert storekeeper not in present
    assert availability.on_shift(site, at(date(2026, 11, 8), 10)) == []


def test_is_absent_now_and_annotation(tech, make_employee):
    other = make_employee("T0002")
    now = datetime.now(TUNIS)
    Absence.objects.create(
        employee=tech,
        starts_at=now.replace(hour=0, minute=0),
        ends_at=now.replace(hour=23, minute=59),
        absence_type="LEAVE",
    )
    assert availability.is_absent(tech)
    assert not availability.is_absent(other)
    flags = dict(
        availability.absent_now(Employee.objects.filter(pk__in=[tech.pk, other.pk])).values_list(
            "pk", "is_absent"
        )
    )
    assert flags == {tech.pk: True, other.pk: False}


def test_shifts_query_count(week, tech, django_assert_max_num_queries):
    assign(week, team=tech.team)
    with django_assert_max_num_queries(8):
        slots = availability.shifts(tech, date(2026, 11, 1), date(2026, 12, 1))
    assert len(slots) == 22
