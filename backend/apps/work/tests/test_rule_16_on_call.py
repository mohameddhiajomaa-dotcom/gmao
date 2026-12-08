"""Règle 16 : une DI urgente hors heures ouvrées (personne de la maintenance en poste sur le site)
prévient la personne d'astreinte (lot 13.2)."""

from datetime import date, datetime, time
from decimal import Decimal
from unittest import mock
from zoneinfo import ZoneInfo

import pytest

from apps.core.models import EventType, Notification
from apps.people.models import Absence, CalendarAssignment, ShiftType, WorkCalendar
from apps.people.services import calendars, oncall
from apps.work.services import requests

pytestmark = pytest.mark.django_db

TUNIS = ZoneInfo("Africa/Tunis")
TUESDAY_NIGHT = datetime(2026, 11, 10, 2, 10, tzinfo=TUNIS)
SUNDAY = datetime(2026, 11, 15, 10, 0, tzinfo=TUNIS)


@pytest.fixture
def nights(site, team):
    calendars.save_shift_type(
        ShiftType(
            site=site,
            code="N",
            label="Nuit",
            start_time=time(21),
            end_time=time(5),
            paid_hours=Decimal(8),
        )
    )
    calendar = calendars.save_calendar(
        WorkCalendar(
            site=site, name="Nuits", regime="CUSTOM", cycle_days=7, pattern=["N"] * 6 + ["OFF"]
        )
    )
    calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=calendar,
            team=team,
            cycle_start=date(2026, 11, 2),
            valid_from=date(2026, 1, 1),
        )
    )
    return calendar


@pytest.fixture
def standby(site, make_employee, make_member):
    user = make_member("technician", site)
    person = make_employee("M0020", "Imen", "Saidi", user=user, work_phone="+216 74 420 240")
    oncall.generate(site, employees=[person], start=date(2026, 11, 9), turns=1)
    return person


def create(user, machine, when, urgency="URGENT"):
    with mock.patch("apps.work.services.requests.timezone.now", return_value=when):
        return requests.create_request(
            user=user, asset=machine, title="Fuite hydraulique", urgency=urgency
        )


def alerts_for(user):
    return Notification.objects.filter(recipient=user, event_type=EventType.ON_CALL_URGENT_WR)


def test_rule_16_night_shift_team_is_notified_not_on_call(
    nights, standby, technician, team_leader_user, requester, machine
):
    request = create(requester, machine, TUESDAY_NIGHT)
    assert request.alert_mode == "ON_SHIFT"
    assert alerts_for(team_leader_user).count() == 1
    assert not alerts_for(standby.user).exists()


def test_rule_16_nobody_on_shift_calls_the_on_call_person(
    nights, standby, technician, requester, machine
):
    request = create(requester, machine, SUNDAY)
    assert request.alert_mode == "ON_CALL"
    assert request.alert_employee == standby
    assert request.alert_phone == "+216 74 420 240"
    assert alerts_for(standby.user).count() == 1


def test_rule_16_no_on_call_falls_back_to_managers(requester, machine, manager_user):
    request = create(requester, machine, SUNDAY)
    assert request.alert_mode == "MANAGERS"
    assert request.alert_employee is None
    assert alerts_for(manager_user).count() == 1


def test_rule_16_on_call_without_account_alerts_managers_and_shows_phone(
    site, make_employee, requester, machine, manager_user
):
    person = make_employee("M0021", "Sami", "Gharsallah", work_phone="+216 74 421 247")
    oncall.generate(site, employees=[person], start=date(2026, 11, 9), turns=1)
    request = create(requester, machine, SUNDAY)
    assert (request.alert_mode, request.alert_employee, request.alert_phone) == (
        "ON_CALL",
        person,
        "+216 74 421 247",
    )
    assert alerts_for(manager_user).count() == 1


def test_rule_16_absent_worker_is_not_on_shift(
    nights, standby, technician, leader, requester, machine
):
    for person in (technician, leader):
        Absence.objects.create(
            employee=person,
            starts_at=datetime(2026, 11, 9, tzinfo=TUNIS),
            ends_at=datetime(2026, 11, 11, tzinfo=TUNIS),
            absence_type="LEAVE",
        )
    request = create(requester, machine, TUESDAY_NIGHT)
    assert request.alert_mode == "ON_CALL"


def test_rule_16_normal_request_alerts_nobody(standby, requester, machine):
    request = create(requester, machine, SUNDAY, urgency="NORMAL")
    assert request.alert_mode == ""
    assert not Notification.objects.filter(event_type=EventType.ON_CALL_URGENT_WR).exists()
