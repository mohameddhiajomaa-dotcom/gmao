"""API des postes, calendriers, affectations, jours fériés et capacité (lot 13.1)."""

from datetime import date, time
from decimal import Decimal

import pytest

from apps.people.models import CalendarAssignment, ShiftType, Team, WorkCalendar
from apps.people.services import calendars, teams

pytestmark = pytest.mark.django_db


@pytest.fixture
def team(site, trades):
    return teams.save_team(
        Team(site=site, code="EQ-MEC", name="Mécanique", specialty=trades["MEC"])
    )


@pytest.fixture
def week(site):
    for code, start, end in (("J", 8, 16), ("N", 21, 5)):
        calendars.save_shift_type(
            ShiftType(
                site=site,
                code=code,
                label=code,
                start_time=time(start),
                end_time=time(end),
                paid_hours=Decimal(8),
            )
        )
    return calendars.save_calendar(
        WorkCalendar(
            site=site,
            name="Journée",
            regime="DAY",
            cycle_days=7,
            pattern=["J", "J", "J", "J", "J", "OFF", "OFF"],
        )
    )


def assign(calendar, **target):
    return calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=calendar,
            cycle_start=date(2026, 11, 2),
            valid_from=date(2026, 1, 1),
            **target,
        )
    )


def test_manager_creates_a_calendar_and_assigns_a_team(api_client, make_member, site, team):
    api_client.force_authenticate(make_member("maintenance_manager", site))
    response = api_client.post(
        "/api/v1/shift-types/",
        {
            "site": str(site.pk),
            "code": "J",
            "label": "Journée",
            "start_time": "08:00",
            "end_time": "16:00",
            "paid_hours": "8",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    response = api_client.post(
        "/api/v1/work-calendars/",
        {
            "site": str(site.pk),
            "name": "Journée",
            "regime": "DAY",
            "cycle_days": 7,
            "pattern": ["J", "J", "J", "J", "J", "OFF", "OFF"],
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    calendar_id = response.json()["id"]
    response = api_client.post(
        "/api/v1/calendar-assignments/",
        {
            "work_calendar": calendar_id,
            "team": str(team.pk),
            "cycle_start": "2026-11-02",
            "valid_from": "2026-11-02",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["team_name"] == "Mécanique"
    response = api_client.post(
        "/api/v1/work-calendars/",
        {"site": str(site.pk), "name": "Faux", "regime": "DAY", "cycle_days": 7, "pattern": ["J"]},
        format="json",
    )
    assert response.status_code == 400
    assert "pattern" in response.json()["errors"]


def test_technician_reads_but_cannot_write(api_client, make_member, site, week):
    api_client.force_authenticate(make_member("technician", site))
    assert api_client.get("/api/v1/work-calendars/").json()["count"] == 1
    response = api_client.post(
        "/api/v1/work-calendars/",
        {"site": str(site.pk), "name": "X", "regime": "DAY", "cycle_days": 1, "pattern": ["J"]},
        format="json",
    )
    assert response.status_code == 403


def test_other_site_is_hidden(api_client, make_member, other_site, week):
    api_client.force_authenticate(make_member("maintenance_manager", other_site))
    assert api_client.get(f"/api/v1/work-calendars/{week.pk}/").status_code == 404


def test_preview_gives_the_code_of_each_team_each_day(api_client, make_member, site, week, team):
    assign(week, team=team)
    api_client.force_authenticate(make_member("maintenance_manager", site))
    response = api_client.get(
        f"/api/v1/work-calendars/{week.pk}/preview/?from=2026-11-06&to=2026-11-08"
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["days"] == ["2026-11-06", "2026-11-07", "2026-11-08"]
    assert body["rows"] == [
        {"target": "team", "id": str(team.pk), "name": "Mécanique", "codes": ["J", "OFF", "OFF"]}
    ]


def test_holidays_need_an_all_sites_role(api_client, make_member, site):
    api_client.force_authenticate(make_member("maintenance_manager", site))
    payload = {"country": "TN", "day": "2026-03-31", "name": "Aïd el-Fitr"}
    assert api_client.post("/api/v1/holidays/", payload, format="json").status_code == 403
    assert api_client.get("/api/v1/holidays/").status_code == 200
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.post("/api/v1/holidays/", payload, format="json")
    assert response.status_code == 201, response.json()


def test_fixed_holidays_endpoint(api_client, make_member):
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.post(
        "/api/v1/holidays/fixed/", {"country": "TN", "year": 2027}, format="json"
    )
    assert response.status_code == 201, response.json()
    assert len(response.json()) == 8
    listed = api_client.get("/api/v1/holidays/?year=2027").json()
    assert listed["count"] == 8


def test_schedule_and_capacity(api_client, make_member, site, week, team, make_employee):
    assign(week, team=team)
    person = make_employee("T0001", team=team)
    make_employee("T0002", team=team)
    api_client.force_authenticate(make_member("maintenance_manager", site))
    response = api_client.get(
        f"/api/v1/employees/{person.pk}/schedule/?from=2026-11-02&to=2026-11-08"
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["has_calendar"] is True
    assert Decimal(body["total"]) == Decimal(40)
    assert [slot["code"] for slot in body["slots"]] == ["J"] * 5
    response = api_client.get(f"/api/v1/teams/{team.pk}/capacity/?from=2026-11-02&to=2026-11-08")
    assert response.status_code == 200, response.json()
    assert Decimal(response.json()["total"]) == Decimal(80)
    assert len(response.json()["members"]) == 2


def test_period_too_long_is_refused(api_client, make_member, site, make_employee):
    person = make_employee("T0001")
    api_client.force_authenticate(make_member("maintenance_manager", site))
    response = api_client.get(
        f"/api/v1/employees/{person.pk}/schedule/?from=2026-01-01&to=2026-03-04"
    )
    assert response.status_code == 400
    assert "to" in response.json()["errors"]
