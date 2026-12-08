from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.people.services import employees as employee_services
from apps.people.services import rates
from apps.work.models import BaseState, TimeEntry, WorkOrderAssignment
from apps.work.services import labor

pytestmark = pytest.mark.django_db
S = BaseState


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


def need(wo, trade, **fields):
    fields.setdefault("planned_hours", Decimal("4"))
    return WorkOrderAssignment(work_order=wo, trade=trade, **fields)


def test_a_labour_need_without_anyone_yet(make_wo, manager_user, trades):
    assignment, warnings = labor.save_assignment(
        need(make_wo(), trades["MEC"], headcount=2), user=manager_user
    )
    assert (assignment.employee, assignment.headcount, warnings) == (None, 2, [])


def test_assigning_someone_notifies_his_account(
    make_wo, manager_user, trades, technician, technician_user
):
    labor.save_assignment(need(make_wo(), trades["MEC"], employee=technician), user=manager_user)
    assert Notification.objects.filter(recipient=technician_user, event_type="WO_ASSIGNED").exists()


def test_an_assignee_from_another_site_is_refused(
    make_wo, manager_user, trades, make_employee, other_site
):
    elsewhere = make_employee("M0099", "Hamza", "Chebbi", site=other_site)
    with pytest.raises(ValidationError) as error:
        labor.save_assignment(need(make_wo(), trades["MEC"], employee=elsewhere), user=manager_user)
    assert "employee" in error.value.message_dict


def test_a_trade_the_person_lacks_is_only_a_warning(make_wo, manager_user, trades, technician):
    _assignment, warnings = labor.save_assignment(
        need(make_wo(), trades["ELE"], employee=technician), user=manager_user
    )
    assert warnings == ["Ce métier n'est pas parmi ceux de la personne."]


def test_the_timer_records_hours_at_the_standard_cost(
    started, technician_user, technician, mec_rates
):
    entry = labor.start_timer(started, user=technician_user)
    assert (entry.employee, entry.origin, entry.ended_at) == (technician, "TIMER", None)
    TimeEntry.objects.filter(pk=entry.pk).update(started_at=timezone.now() - timedelta(hours=2))
    entry = labor.stop_timer(started, user=technician_user)
    assert entry.hours == Decimal("2.00")
    assert (entry.hourly_rate, entry.cost) == (Decimal("18.500"), Decimal("37.000"))


def test_one_running_timer_per_person(
    started, make_wo, manager_user, move, technician, technician_user
):
    other = move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)
    labor.start_timer(started, user=technician_user)
    with pytest.raises(BusinessRuleError) as error:
        labor.start_timer(other, user=technician_user)
    assert error.value.code == "timer_running"
    assert started.code in error.value.message


def test_the_timer_needs_a_started_work_order(
    make_wo, manager_user, move, technician_user, technician
):
    wo = move(make_wo(lead_employee=technician), manager_user, S.APPROVED)
    with pytest.raises(BusinessRuleError) as error:
        labor.start_timer(wo, user=technician_user)
    assert error.value.code == "not_in_progress"


def test_completion_waits_for_the_running_timers(started, technician_user, manager_user, move):
    labor.start_timer(started, user=technician_user)
    with pytest.raises(BusinessRuleError) as error:
        move(started, manager_user, S.COMPLETED)
    assert error.value.code == "conditions_missing"
    labor.stop_timer(started, user=technician_user)
    assert move(started, manager_user, S.COMPLETED).base_state == S.COMPLETED


def test_manual_entries(started, technician_user, technician, mec_rates):
    yesterday = timezone.now() - timedelta(days=1)
    entry = labor.add_time_entry(
        started,
        user=technician_user,
        employee=technician,
        started_at=yesterday,
        hours=Decimal("2.5"),
    )
    assert (entry.origin, entry.cost) == ("MANUAL", Decimal("46.250"))
    with pytest.raises(ValidationError) as error:
        labor.add_time_entry(
            started,
            user=technician_user,
            employee=technician,
            started_at=yesterday,
            hours=Decimal("25"),
        )
    assert "hours" in error.value.message_dict
    with pytest.raises(ValidationError) as error:
        labor.add_time_entry(
            started,
            user=technician_user,
            employee=technician,
            started_at=timezone.now() + timedelta(hours=3),
            hours=Decimal("1"),
        )
    assert "started_at" in error.value.message_dict


def test_an_entry_keeps_the_rate_of_its_date(
    org, trades, started, manager_user, technician, mec_rates
):
    june_2025 = timezone.make_aware(datetime(2025, 6, 2, 8, 0))
    entry = labor.add_time_entry(
        started, user=manager_user, employee=technician, started_at=june_2025, hours=Decimal("1")
    )
    rates.add_labor_rate(
        organisation=org,
        trade=trades["MEC"],
        category="TECHNICIAN",
        hourly_cost=Decimal("20"),
        valid_from=date(2027, 1, 1),
    )
    labor.update_time_entry(entry, user=manager_user, comment="Corrigé")
    entry.refresh_from_db()
    assert entry.hourly_rate == Decimal("17.205")


def test_a_person_without_a_trade_logs_hours_without_a_cost(
    started, manager_user, make_employee, mec_rates
):
    helper = make_employee("M0050", "Sami", "Gharsallah", trades=[])
    entry = labor.add_time_entry(
        started,
        user=manager_user,
        employee=helper,
        started_at=timezone.now() - timedelta(hours=3),
        hours=Decimal("1"),
    )
    assert (entry.hourly_rate, entry.cost) == (None, None)


def test_who_logs_hours_for_whom(
    started, technician_user, other_technician, team_leader_user, technician, team
):
    with pytest.raises(ValidationError) as error:
        labor.add_time_entry(
            started,
            user=technician_user,
            employee=other_technician,
            started_at=timezone.now() - timedelta(hours=2),
            hours=Decimal("1"),
        )
    assert error.value.message_dict["employee"] == [
        "Vous ne pouvez pointer que vos propres heures."
    ]
    started.team = team
    started.save()
    labor.add_time_entry(
        started,
        user=team_leader_user,
        employee=technician,
        started_at=timezone.now() - timedelta(hours=2),
        hours=Decimal("1"),
    )


def test_a_person_who_logged_hours_is_not_deleted(started, manager_user, make_employee):
    helper = make_employee("M0060", "Marwen", "Toumi")
    labor.add_time_entry(
        started,
        user=manager_user,
        employee=helper,
        started_at=timezone.now() - timedelta(hours=2),
        hours=Decimal("1"),
    )
    with pytest.raises(BusinessRuleError) as error:
        employee_services.delete_employee(helper)
    assert error.value.code == "has_history"


def test_a_planned_assignee_is_not_deleted(make_wo, manager_user, trades, make_employee):
    helper = make_employee("M0061", "Imen", "Saidi")
    labor.save_assignment(need(make_wo(), trades["MEC"], employee=helper), user=manager_user)
    with pytest.raises(BusinessRuleError) as error:
        employee_services.delete_employee(helper)
    assert error.value.code == "has_history"


def test_timer_and_entries_through_the_api(
    api_client, started, technician_user, technician, mec_rates
):
    api_client.force_authenticate(technician_user)
    base = f"/api/v1/work-orders/{started.id}"
    response = api_client.post(f"{base}/timer/start/", {}, format="json")
    assert response.status_code == 201, response.json()
    assert response.json()["is_running"] is True
    wo = api_client.get(f"{base}/").json()
    assert wo["running_timers"] == [technician.full_name]
    stopped = api_client.post(f"{base}/timer/stop/", {}, format="json")
    assert stopped.status_code == 200, stopped.json()
    rows = api_client.get(f"{base}/time-entries/").json()
    assert len(rows) == 1 and rows[0]["origin"] == "TIMER"


def test_mine_includes_the_assigned_work_orders(
    api_client, make_wo, manager_user, trades, technician, technician_user
):
    wo = make_wo()
    labor.save_assignment(need(wo, trades["MEC"], employee=technician), user=manager_user)
    api_client.force_authenticate(technician_user)
    codes = [
        row["code"]
        for row in api_client.get("/api/v1/work-orders/", {"mine": "true"}).json()["results"]
    ]
    assert codes == [wo.code]
    planned = api_client.get(f"/api/v1/work-orders/{wo.id}/").json()["planned_hours"]
    assert Decimal(planned) == Decimal("4.00")


def test_the_team_leader_reassigns_on_his_team(
    api_client, make_wo, team, trades, team_leader_user, technician
):
    wo = make_wo(team=team)
    api_client.force_authenticate(team_leader_user)
    response = api_client.post(
        f"/api/v1/work-orders/{wo.id}/assignments/",
        {"trade": str(trades["MEC"].id), "employee": str(technician.id), "planned_hours": "3"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["warnings"] == []
