"""Bloc 2.2 (E56) : organisation d'une personne dans sa fiche."""

from datetime import datetime, time, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.people.models import (
    Absence,
    CalendarAssignment,
    ShiftType,
    Team,
    WorkCalendar,
)
from apps.people.services import calendars, employees, teams

pytestmark = pytest.mark.django_db
URL = "/api/v1/employees/"


@pytest.fixture
def crew(site, maintenance, manager, make_employee, trades, titles):
    """Service maintenance (responsable : Karim), équipe mécanique (chef : Hichem) de trois
    techniciens actifs et un inactif ; Amine rend compte à Hichem."""
    maintenance.head = manager
    maintenance.save()
    leader = make_employee(
        "M0003",
        "Hichem",
        "Jlassi",
        job_title=titles["CHEF"],
        department=maintenance,
        manager=manager,
        trades=[trades["MEC"]],
    )
    team = teams.save_team(Team(site=site, code="EQ-MEC", name="Mécanique", leader=leader))
    amine = make_employee(
        "M0006",
        "Amine",
        "Mansour",
        team=team,
        department=maintenance,
        manager=leader,
        trades=[trades["MEC"], trades["ELE"]],
    )
    make_employee("M0007", "Bilel", "Haddad", team=team, manager=leader)
    make_employee("M0008", "Sami", "Kefi", team=team)
    gone = make_employee("M0009", "Omar", "Zid", team=team)
    employees.deactivate(gone)
    return {"leader": leader, "amine": amine, "team": team}


def organisation(api_client, user, employee):
    api_client.force_authenticate(user)
    return api_client.get(f"{URL}{employee.id}/organisation/")


def names(people):
    return sorted(person["full_name"] for person in people)


def test_the_whole_chain(api_client, admin, crew, site, maintenance):
    body = organisation(api_client, admin, crew["amine"]).json()
    assert body["site"]["code"] == "SFX"
    assert body["department"]["name"] == "Service maintenance"
    assert body["department"]["head"]["full_name"] == "Karim Trabelsi"
    assert body["team"]["name"] == "Mécanique"
    assert body["team"]["leader"]["full_name"] == "Hichem Jlassi"
    assert names(body["team"]["members"]) == ["Amine Mansour", "Bilel Haddad", "Sami Kefi"]
    assert body["manager"]["full_name"] == "Hichem Jlassi"
    assert body["job_title"] == "Technicien"
    primary = [row for row in body["trades"] if row["is_primary"]]
    assert [row["name"] for row in primary] == ["Mécanique"] and len(body["trades"]) == 2
    leader = organisation(api_client, admin, crew["leader"]).json()
    assert names(leader["reports"]) == ["Amine Mansour", "Bilel Haddad"]


def test_today_follows_the_calendar_and_absences(api_client, admin, crew, site):
    amine = crew["amine"]
    calendars.save_shift_type(
        ShiftType(
            site=site,
            code="J",
            label="Journée",
            start_time=time(8),
            end_time=time(16),
            paid_hours=Decimal("8"),
        )
    )
    week = calendars.save_calendar(
        WorkCalendar(site=site, name="Journée", regime="CUSTOM", cycle_days=1, pattern=["J"])
    )
    calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=week,
            employee=amine,
            cycle_start=timezone.localdate() - timedelta(days=10),
            valid_from=timezone.localdate() - timedelta(days=10),
        )
    )
    body = organisation(api_client, admin, amine).json()
    assert body["calendar"]["name"] == "Journée"
    assert body["today"]["kind"] == "SHIFT" and body["today"]["shift_code"] == "J"
    start = timezone.make_aware(datetime.combine(timezone.localdate(), time(0)))
    Absence.objects.create(
        employee=amine,
        starts_at=start,
        ends_at=start + timedelta(days=1),
        absence_type="LEAVE",
    )
    today = organisation(api_client, admin, amine).json()["today"]
    assert (today["kind"], today["absence_kind"]) == ("ABSENT", "LEAVE")


def test_a_person_without_team_or_department(api_client, admin, make_employee):
    loner = make_employee("M0042", "Nour", "Saidi")
    body = organisation(api_client, admin, loner).json()
    assert (body["team"], body["department"], body["manager"], body["reports"]) == (
        None,
        None,
        None,
        [],
    )
    assert body["calendar"] is None and body["today"]["kind"] == "OFF"


def test_a_technician_reads_his_own_but_not_another(api_client, make_member, site, crew):
    user = make_member("technician", site)
    employees.link_user(crew["amine"], user)
    body = organisation(api_client, user, crew["amine"])
    assert body.status_code == 200
    members = body.json()["team"]["members"]
    assert {member["full_name"]: member["readable"] for member in members}["Amine Mansour"]
    assert not {member["full_name"]: member["readable"] for member in members}["Bilel Haddad"]
    assert organisation(api_client, user, crew["leader"]).status_code == 404


def test_no_sensitive_data(api_client, admin, crew):
    body = organisation(api_client, admin, crew["amine"]).json()
    text = str(body)
    for key in ("emergency", "hourly", "rate", "fitness"):
        assert key not in text
