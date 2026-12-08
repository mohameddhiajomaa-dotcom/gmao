"""Postes, calendriers de travail, affectations et jours fériés (lot 13.1)."""

from datetime import date, time
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.core.rbac import has_perm_somewhere
from apps.people.models import CalendarAssignment, Holiday, ShiftType, Team, WorkCalendar
from apps.people.services import calendars, teams

pytestmark = pytest.mark.django_db


@pytest.fixture
def day_shift(site):
    return calendars.save_shift_type(
        ShiftType(
            site=site,
            code="J",
            label="Journée",
            start_time=time(8),
            end_time=time(16),
            paid_hours=Decimal("8"),
        )
    )


@pytest.fixture
def week(site, day_shift):
    return calendars.save_calendar(
        WorkCalendar(
            site=site,
            name="Journée",
            regime="DAY",
            cycle_days=7,
            pattern=["J", "J", "J", "J", "J", "OFF", "OFF"],
        )
    )


@pytest.fixture
def team(site, trades):
    return teams.save_team(
        Team(site=site, code="EQ-MEC", name="Mécanique", specialty=trades["MEC"])
    )


def assign(calendar, *, valid_from, team=None, employee=None, valid_to=None):
    return calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=calendar,
            team=team,
            employee=employee,
            cycle_start=date(2026, 1, 5),
            valid_from=valid_from,
            valid_to=valid_to,
        )
    )


def test_pattern_must_match_cycle_and_site_shifts(site, other_site, day_shift):
    with pytest.raises(ValidationError) as error:
        calendars.save_calendar(
            WorkCalendar(site=site, name="Faux", regime="DAY", cycle_days=7, pattern=["J"] * 5)
        )
    assert "pattern" in error.value.message_dict
    calendars.save_shift_type(
        ShiftType(
            site=other_site,
            code="N",
            label="Nuit",
            start_time=time(21),
            end_time=time(5),
            paid_hours=Decimal("8"),
        )
    )
    with pytest.raises(ValidationError) as error:
        calendars.save_calendar(
            WorkCalendar(site=site, name="Nuit", regime="CUSTOM", cycle_days=1, pattern=["N"])
        )
    assert "pattern" in error.value.message_dict


def test_shift_code_unique_on_site(site, other_site, day_shift):
    with pytest.raises(ValidationError) as error:
        calendars.save_shift_type(
            ShiftType(
                site=site,
                code="j",
                label="Autre",
                start_time=time(7),
                end_time=time(15),
                paid_hours=Decimal("8"),
            )
        )
    assert "code" in error.value.message_dict
    other = calendars.save_shift_type(
        ShiftType(
            site=other_site,
            code="J",
            label="Journée",
            start_time=time(8),
            end_time=time(16),
            paid_hours=Decimal("8"),
        )
    )
    assert other.pk
    assert ShiftType(start_time=time(21), end_time=time(5)).crosses_midnight


def test_assignment_targets_exactly_one(week, team, make_employee):
    person = make_employee("T0001", team=team)
    with pytest.raises(ValidationError):
        assign(week, valid_from=date(2026, 1, 5), team=team, employee=person)
    with pytest.raises(ValidationError):
        assign(week, valid_from=date(2026, 1, 5))


def test_new_assignment_closes_the_previous_one(week, team):
    first = assign(week, valid_from=date(2026, 1, 5), team=team)
    assign(week, valid_from=date(2026, 3, 2), team=team)
    first.refresh_from_db()
    assert first.valid_to == date(2026, 3, 1)


def test_overlapping_assignment_is_refused(week, team):
    assign(week, valid_from=date(2026, 3, 2), team=team)
    with pytest.raises(ValidationError) as error:
        assign(week, valid_from=date(2026, 1, 5), team=team)
    assert "valid_from" in error.value.message_dict


def test_assignment_target_on_calendar_site(week, other_site, trades):
    elsewhere = teams.save_team(
        Team(site=other_site, code="EQ-SOU", name="Sousse", specialty=trades["MEC"])
    )
    with pytest.raises(ValidationError) as error:
        assign(week, valid_from=date(2026, 1, 5), team=elsewhere)
    assert "team" in error.value.message_dict


def test_fixed_holidays_are_idempotent(org):
    first = calendars.fixed_holidays(org, country="TN", year=2026)
    calendars.fixed_holidays(org, country="TN", year=2026)
    assert len(first) == 8
    days = set(Holiday.objects.filter(organisation=org).values_list("day", flat=True))
    assert len(days) == 8
    assert date(2026, 1, 14) in days and date(2026, 10, 15) in days


def test_roles_hold_the_calendar_permissions(make_member, site):
    manager = make_member("maintenance_manager", site)
    leader = make_member("team_leader", site)
    technician = make_member("technician", site)
    assert has_perm_somewhere(manager, "people.approve_overtime")
    assert has_perm_somewhere(leader, "people.manage_team_absence")
    assert has_perm_somewhere(technician, "people.view_workcalendar")
    assert not has_perm_somewhere(technician, "people.add_absence")
