"""Planning : backlog, événements et à réaffecter (lot 17.1)."""

from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from apps.people.models import Absence, Holiday
from apps.people.services import oncall
from apps.work.models import BaseState as S
from apps.work.models import WorkOrderAssignment
from apps.work.services import labor, planning

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")
MONDAY = date(2026, 11, 23)


def at(day, hour):
    return datetime(day.year, day.month, day.day, hour, tzinfo=TUNIS)


def need(work_order, user, trade, *, employee=None, start=None, hours=4):
    assignment, _warnings = labor.save_assignment(
        WorkOrderAssignment(
            work_order=work_order,
            trade=trade,
            employee=employee,
            planned_hours=Decimal(hours),
            scheduled_start=at(MONDAY, start) if start is not None else None,
            scheduled_end=at(MONDAY, start + hours) if start is not None else None,
        ),
        user=user,
    )
    return assignment


@pytest.fixture
def approved(make_wo, manager_user, move):
    def make(**fields):
        fields.setdefault("estimated_hours", Decimal(3))
        return move(make_wo(**fields), manager_user, S.APPROVED)

    return make


def test_backlog_lists_orders_with_hours_to_plan(
    approved, manager_user, planner_user, trades, technician, move
):
    bare = approved(title="Sans affectation", priority=1)
    half = approved(title="Affectation sans créneau", priority=3)
    need(half, manager_user, trades["ELE"], hours=2)
    done = approved(title="Entièrement planifié")
    need(done, manager_user, trades["MEC"], employee=technician, start=8)
    closed = approved(title="Annulé")
    move(closed, manager_user, S.CANCELLED)
    rows = planning.backlog(planner_user, site_id=bare.site_id)
    assert [row["title"] for row in rows] == ["Sans affectation", "Affectation sans créneau"]
    assert rows[0]["hours_to_plan"] == Decimal(3)
    assert rows[1]["trades"] == [
        {"trade": trades["ELE"].pk, "code": "ELE", "name": "Électricité", "hours": Decimal(2)}
    ]


def test_events_of_the_week(
    approved, manager_user, planner_user, trades, technician, leader, day_shifts, org, site
):
    order = approved(title="Graissage")
    need(order, manager_user, trades["MEC"], employee=technician, start=8, hours=3)
    Absence.objects.create(
        employee=leader,
        starts_at=at(MONDAY, 0),
        ends_at=at(date(2026, 11, 25), 0),
        absence_type="LEAVE",
    )
    Holiday.objects.create(organisation=org, site=site, day=date(2026, 11, 26), name="Fête")
    oncall.generate(site, employees=[technician], start=MONDAY, turns=1)
    result = planning.events(planner_user, site_id=site.pk, start=MONDAY, end=date(2026, 11, 29))
    assert {row["name"] for row in result["resources"]} >= {"Amine Mansour", "Hichem Jlassi"}
    [event] = result["assignments"]
    assert (event["code"], event["employee"], event["start"]) == (
        order.code,
        technician.pk,
        at(MONDAY, 8),
    )
    assert [row["employee"] for row in result["absences"]] == [leader.pk]
    assert result["holidays"] == [{"day": date(2026, 11, 26), "name": "Fête"}]
    assert result["on_call"][0]["employee"] == technician.pk


def test_events_give_shifts_and_daily_loads(
    approved, manager_user, planner_user, trades, technician, day_shifts, site
):
    order = approved(title="Graissage")
    need(order, manager_user, trades["MEC"], employee=technician, start=8, hours=3)
    result = planning.events(planner_user, site_id=site.pk, start=MONDAY, end=date(2026, 11, 29))
    mine = [row for row in result["shifts"] if row["employee"] == technician.pk]
    assert [row["code"] for row in mine] == ["J"] * 5
    assert (mine[0]["start"], mine[0]["end"]) == (at(MONDAY, 7), at(MONDAY, 15))
    loads = {row["day"]: row for row in result["loads"] if row["employee"] == technician.pk}
    assert len(loads) == 7
    assert (loads[MONDAY]["load"], loads[MONDAY]["capacity"]) == (Decimal("3.00"), Decimal("8.00"))
    saturday = loads[date(2026, 11, 28)]
    assert (saturday["load"], saturday["capacity"]) == (Decimal("0.00"), Decimal("0.00"))
    assert result["overloads"] == []


def test_events_load_over_capacity_stays_an_overload(
    approved, manager_user, planner_user, trades, technician, day_shifts, site
):
    order = approved(title="Révision")
    need(order, manager_user, trades["MEC"], employee=technician, start=6, hours=10)
    result = planning.events(planner_user, site_id=site.pk, start=MONDAY, end=date(2026, 11, 29))
    [monday] = [
        row for row in result["loads"] if row["employee"] == technician.pk and row["day"] == MONDAY
    ]
    assert (monday["load"], monday["capacity"]) == (Decimal("10.00"), Decimal("8.00"))
    assert result["overloads"] == [
        {
            "employee": technician.pk,
            "day": MONDAY,
            "load": Decimal("10.00"),
            "capacity": Decimal("8.00"),
        }
    ]


def test_team_leader_sees_only_the_team(
    api_client, approved, team_leader_user, technician, other_technician, site
):
    api_client.force_authenticate(team_leader_user)
    response = api_client.get(
        "/api/v1/planning/events/",
        {"site": str(site.pk), "from": "2026-11-23", "to": "2026-11-29"},
    )
    assert response.status_code == 200, response.json()
    names = {row["name"] for row in response.json()["resources"]}
    assert "Amine Mansour" in names and "Bilel Haddad" not in names


def test_technician_has_no_planning(api_client, technician_user, site):
    api_client.force_authenticate(technician_user)
    response = api_client.get("/api/v1/planning/backlog/", {"site": str(site.pk)})
    assert response.status_code == 403


def test_window_is_limited(api_client, planner_user, site):
    api_client.force_authenticate(planner_user)
    response = api_client.get(
        "/api/v1/planning/events/",
        {"site": str(site.pk), "from": "2026-11-01", "to": "2027-02-01"},
    )
    assert response.status_code == 400


def test_to_reassign(approved, manager_user, planner_user, trades, technician, site):
    order = approved(title="Vidange")
    assignment = need(order, manager_user, trades["MEC"], employee=technician, start=8)
    WorkOrderAssignment.objects.filter(pk=assignment.pk).update(
        to_reassign=True, to_reassign_reason="Congé du 23/11"
    )
    rows = planning.to_reassign(planner_user, site_id=site.pk)
    assert [(row["code"], row["reason"]) for row in rows] == [(order.code, "Congé du 23/11")]


def test_events_carry_filter_fields(approved, manager_user, planner_user, trades, technician, site):
    """Bloc 6.4 : champs du filtre et des synthèses (semaine d'échéance, emplacements…)."""
    from apps.work.models import WorkOrder

    order = approved(title="Graissage presse")
    WorkOrder.objects.filter(pk=order.pk).update(pm_due_date=date(2026, 11, 24))
    order.refresh_from_db()
    assignment = need(order, manager_user, trades["MEC"], employee=technician, start=8, hours=2)
    WorkOrderAssignment.objects.filter(pk=assignment.pk).update(
        scheduled_start=datetime(2026, 12, 3, 8, tzinfo=TUNIS),
        scheduled_end=datetime(2026, 12, 3, 10, tzinfo=TUNIS),
    )
    result = planning.events(
        planner_user, site_id=site.pk, start=date(2026, 11, 30), end=date(2026, 12, 6)
    )
    row = next(row for row in result["assignments"] if row["work_order"] == order.pk)
    assert row["out_of_week"] is True
    assert (row["due_week_start"], row["due_week_end"]) == (date(2026, 11, 23), date(2026, 11, 29))
    assert row["wo_category"] == "CORRECTIVE"
    assert row["machine"]["code"] == "PR-400"
    assert row["locations"] and all(entry["name"] for entry in row["locations"])
    person = next(row for row in result["resources"] if row["id"] == technician.pk)
    assert [trade["code"] for trade in person["trades"]] == ["MEC"]
    assert person["primary_trade"] == trades["MEC"].pk


def test_backlog_carries_filter_fields(approved, planner_user, site):
    from apps.work.models import WorkOrder

    order = approved(title="Préventif")
    WorkOrder.objects.filter(pk=order.pk).update(pm_due_date=date(2026, 11, 24))
    row = planning.backlog(planner_user, site_id=site.pk)[0]
    assert row["pm_due_date"] == date(2026, 11, 24)
    assert row["due_week_start"] == date(2026, 11, 23)
    assert row["out_of_week"] is False
    assert row["wo_category"] == "CORRECTIVE"
