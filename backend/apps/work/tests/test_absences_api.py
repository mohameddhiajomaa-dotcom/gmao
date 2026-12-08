"""API des absences et des heures supplémentaires (lot 13.1, règle 15)."""

from datetime import date, datetime, time
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from apps.people.models import Absence, Overtime
from apps.people.services import absences
from apps.work.models import WorkOrderAssignment
from apps.work.services import labor

pytestmark = pytest.mark.django_db

TUNIS = ZoneInfo("Africa/Tunis")


def at(day: date, hour: int = 0) -> str:
    return datetime.combine(day, time(hour), tzinfo=TUNIS).isoformat()


def payload(employee, start=date(2026, 11, 19), end=date(2026, 11, 22)):
    return {
        "employee": str(employee.pk),
        "absence_type": "LEAVE",
        "starts_at": at(start),
        "ends_at": at(end),
        "comment": "",
    }


def test_creation_returns_the_assignments_to_reassign(
    api_client, make_wo, technician, trades, manager_user
):
    work_order = make_wo()
    labor.save_assignment(
        WorkOrderAssignment(
            work_order=work_order,
            trade=trades["MEC"],
            employee=technician,
            planned_hours=Decimal(4),
            scheduled_start=datetime(2026, 11, 20, 8, tzinfo=TUNIS),
            scheduled_end=datetime(2026, 11, 20, 12, tzinfo=TUNIS),
        ),
        user=manager_user,
    )
    api_client.force_authenticate(manager_user)
    response = api_client.post("/api/v1/absences/", payload(technician), format="json")
    assert response.status_code == 201, response.json()
    touched = response.json()["to_reassign"]
    assert [row["work_order_code"] for row in touched] == [work_order.code]
    assignments = api_client.get(f"/api/v1/work-orders/{work_order.pk}/assignments/").json()
    rows = assignments["results"] if isinstance(assignments, dict) else assignments
    assert rows[0]["to_reassign"] is True


def test_team_leader_sees_and_declares_for_his_team_only(
    api_client, team_leader_user, technician, other_technician
):
    api_client.force_authenticate(team_leader_user)
    assert (
        api_client.post("/api/v1/absences/", payload(technician), format="json").status_code == 201
    )
    response = api_client.post("/api/v1/absences/", payload(other_technician), format="json")
    assert response.status_code in (400, 403)
    absences.save_absence(
        Absence(
            employee=other_technician,
            starts_at=datetime(2026, 12, 1, tzinfo=TUNIS),
            ends_at=datetime(2026, 12, 2, tzinfo=TUNIS),
            absence_type="TRAINING",
        )
    )
    listed = api_client.get("/api/v1/absences/").json()
    assert [row["employee"] for row in listed["results"]] == [str(technician.pk)]


def test_technician_sees_only_his_own(api_client, technician_user, technician, other_technician):
    for person in (technician, other_technician):
        absences.save_absence(
            Absence(
                employee=person,
                starts_at=datetime(2026, 12, 1, tzinfo=TUNIS),
                ends_at=datetime(2026, 12, 2, tzinfo=TUNIS),
                absence_type="LEAVE",
            )
        )
    api_client.force_authenticate(technician_user)
    listed = api_client.get("/api/v1/absences/").json()
    assert [row["employee"] for row in listed["results"]] == [str(technician.pk)]
    response = api_client.post("/api/v1/absences/", payload(technician), format="json")
    assert response.status_code == 403


def test_requester_sees_nothing(api_client, requester):
    api_client.force_authenticate(requester)
    assert api_client.get("/api/v1/absences/").status_code == 403
    assert api_client.get("/api/v1/overtime/").status_code == 403


def test_overtime_approve_and_reject(api_client, team_leader_user, manager_user, technician):
    api_client.force_authenticate(team_leader_user)
    body = {
        "employee": str(technician.pk),
        "starts_at": at(date(2026, 11, 21), 8),
        "ends_at": at(date(2026, 11, 21), 12),
        "reason": "Arrêt ligne",
    }
    created = api_client.post("/api/v1/overtime/", body, format="json")
    assert created.status_code == 201, created.json()
    assert created.json()["status"] == "PENDING"
    overtime_id = created.json()["id"]
    assert api_client.post(f"/api/v1/overtime/{overtime_id}/approve/").status_code == 403
    api_client.force_authenticate(manager_user)
    response = api_client.post(f"/api/v1/overtime/{overtime_id}/approve/")
    assert response.status_code == 200, response.json()
    assert response.json()["status"] == "APPROVED"
    assert api_client.post(f"/api/v1/overtime/{overtime_id}/reject/").status_code == 400
    assert Overtime.objects.get(pk=overtime_id).decided_by == manager_user


def test_employee_list_shows_absent_now(api_client, manager_user, technician, other_technician):
    now = datetime.now(TUNIS)
    absences.save_absence(
        Absence(
            employee=technician,
            starts_at=now.replace(hour=0, minute=0),
            ends_at=now.replace(hour=23, minute=59),
            absence_type="LEAVE",
        )
    )
    api_client.force_authenticate(manager_user)
    rows = api_client.get("/api/v1/employees/").json()["results"]
    flags = {row["id"]: row["is_absent"] for row in rows}
    assert flags[str(technician.pk)] is True
    assert flags[str(other_technician.pk)] is False
    absent = api_client.get("/api/v1/employees/?absent=true").json()["results"]
    assert [row["id"] for row in absent] == [str(technician.pk)]
    detail = api_client.get(f"/api/v1/employees/{technician.pk}/").json()
    assert detail["is_absent"] is True
