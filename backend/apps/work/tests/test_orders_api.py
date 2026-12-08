from datetime import timedelta

import pytest
from django.utils import timezone

from apps.work.models import BaseState, WorkOrder, WorkOrderStatus
from apps.work.services import requests

pytestmark = pytest.mark.django_db
S = BaseState
URL = "/api/v1/work-orders/"


def status_id(org, state):
    return str(WorkOrderStatus.objects.get(organisation=org, base_state=state).id)


def test_the_technician_reads_the_work_orders_of_his_site_only(
    api_client, make_wo, technician_user, other_machine
):
    mine = make_wo()
    elsewhere = make_wo(asset=other_machine)
    api_client.force_authenticate(technician_user)
    listed = api_client.get(URL).json()
    assert [row["code"] for row in listed["results"]] == [mine.code]
    assert api_client.get(f"{URL}{elsewhere.id}/").status_code == 404
    assert api_client.post(URL, {"title": "x"}, format="json").status_code == 403


def test_the_technician_starts_his_own_work_order_only(
    api_client, org, make_wo, manager_user, move, technician, technician_user, other_technician
):
    mine = move(make_wo(lead_employee=technician), manager_user, S.APPROVED)
    theirs = move(make_wo(lead_employee=other_technician), manager_user, S.APPROVED)
    api_client.force_authenticate(technician_user)
    body = {"to_status": status_id(org, S.IN_PROGRESS), "comment": ""}
    response = api_client.post(f"{URL}{mine.id}/transition/", body, format="json")
    assert response.status_code == 200, response.json()
    assert response.json()["base_state"] == "IN_PROGRESS"
    assert response.json()["can_execute"] is True
    assert api_client.post(f"{URL}{theirs.id}/transition/", body, format="json").status_code == 403


def test_the_team_leader_starts_a_work_order_of_his_team(
    api_client, org, make_wo, manager_user, move, team, team_leader_user
):
    wo = move(make_wo(team=team), manager_user, S.APPROVED)
    api_client.force_authenticate(team_leader_user)
    body = {"to_status": status_id(org, S.IN_PROGRESS)}
    assert api_client.post(f"{URL}{wo.id}/transition/", body, format="json").status_code == 200


def test_the_storekeeper_reads_without_any_transition(api_client, make_wo, make_member, site):
    wo = make_wo()
    api_client.force_authenticate(make_member("storekeeper", site))
    assert api_client.get(f"{URL}{wo.id}/").status_code == 200
    assert api_client.get(f"{URL}{wo.id}/transitions/").json() == []


def test_transitions_list_missing_conditions(api_client, make_wo, improvement, manager_user, move):
    parent = move(
        make_wo(wo_type=improvement), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED
    )
    make_wo(parent=parent)
    api_client.force_authenticate(manager_user)
    rows = {
        row["base_state"]: row for row in api_client.get(f"{URL}{parent.id}/transitions/").json()
    }
    assert rows["CLOSED"]["missing"] == ["Des sous-OT sont encore ouverts."]
    assert rows["IN_PROGRESS"]["comment_required"] is True


def test_filters(
    api_client,
    make_wo,
    improvement,
    manager_user,
    move,
    technician,
    technician_user,
    machine,
    component,
):
    mine = make_wo(lead_employee=technician, due_date=timezone.now() - timedelta(days=1))
    on_component = make_wo(asset=component, title="Moteur")
    closed = move(
        make_wo(wo_type=improvement),
        manager_user,
        S.APPROVED,
        S.IN_PROGRESS,
        S.COMPLETED,
        S.CLOSED,
    )
    api_client.force_authenticate(technician_user)

    def codes(**params):
        return {row["code"] for row in api_client.get(URL, params).json()["results"]}

    assert codes(mine="true") == {mine.code}
    assert closed.code not in codes(open="true")
    assert codes(asset=str(machine.id)) == {mine.code, on_component.code, closed.code}
    assert codes(asset=str(component.id)) == {on_component.code}
    assert codes(overdue="true") == {mine.code}


def test_status_history(api_client, make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.WAITING_APPROVAL, S.DRAFT, comment="Préciser la cible")
    api_client.force_authenticate(manager_user)
    rows = api_client.get(f"{URL}{wo.id}/status-history/").json()
    assert [row["to_base_state"] for row in rows] == ["DRAFT", "WAITING_APPROVAL", "DRAFT"]
    assert rows[-1]["comment"] == "Préciser la cible"


def test_export_headers(api_client, make_wo, manager_user):
    make_wo()
    api_client.force_authenticate(manager_user)
    response = api_client.get(f"{URL}export/", {"file_format": "csv"})
    header = response.content.decode("utf-8-sig").splitlines()[0]
    assert header.startswith("Code;Titre;Type;Priorité;Statut;Site;Cible")


def test_search_finds_a_work_order(api_client, make_wo, manager_user):
    wo = make_wo()
    api_client.force_authenticate(manager_user)
    results = api_client.get("/api/v1/search/", {"q": wo.code}).json()
    assert (results[0]["type"], results[0]["link"]) == ("work_orders", f"/work-orders/{wo.id}")


def test_hr_does_not_read_work_orders(api_client, make_member):
    api_client.force_authenticate(make_member("hr"))
    assert api_client.get(URL).status_code == 403


def test_converting_a_request_through_the_api(api_client, requester, manager_user, machine):
    wr = requests.create_request(user=requester, asset=machine, title="Bruit")
    api_client.force_authenticate(manager_user)
    response = api_client.post(
        f"/api/v1/work-requests/{wr.id}/convert/", {"priority": 2}, format="json"
    )
    assert response.status_code == 201, response.json()
    wo = WorkOrder.objects.get(pk=response.json()["id"])
    assert (wo.priority, wo.base_state) == (2, "APPROVED")
    api_client.force_authenticate(requester)
    row = api_client.get(f"/api/v1/work-requests/{wr.id}/").json()
    assert (row["work_order_code"], row["work_order_state"]) == (wo.code, "APPROVED")


def test_updating_needs_the_version(api_client, make_wo, manager_user):
    wo = make_wo()
    api_client.force_authenticate(manager_user)
    assert api_client.patch(f"{URL}{wo.id}/", {"priority": 1}, format="json").status_code == 400
    response = api_client.patch(
        f"{URL}{wo.id}/", {"priority": 1, "version": wo.version}, format="json"
    )
    assert response.status_code == 200, response.json()
    stale = api_client.patch(f"{URL}{wo.id}/", {"priority": 2, "version": 1}, format="json")
    assert stale.status_code == 409
