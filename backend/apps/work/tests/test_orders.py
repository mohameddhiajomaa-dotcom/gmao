import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError, StaleVersionError
from apps.core.models import Notification
from apps.people.models import Team
from apps.people.services import teams
from apps.work.models import BaseState, RequestStatus, WorkOrder, WorkOrderStatus
from apps.work.permissions import has_wo_perm
from apps.work.services import orders, requests, workflow

pytestmark = pytest.mark.django_db
S = BaseState


def test_a_work_order_gets_a_code_the_initial_status_and_a_history_line(make_wo, machine):
    wo = make_wo()
    assert wo.code == f"OT-{timezone.localdate().year}-00001"
    assert (wo.status.code, wo.base_state, wo.site) == ("DRAFT", "DRAFT", machine.site)
    history = list(wo.status_history.all())
    assert len(history) == 1 and history[0].from_status is None


def test_a_work_order_needs_a_target(make_wo):
    with pytest.raises(ValidationError) as error:
        make_wo(asset=None)
    assert "asset" in error.value.message_dict


def test_team_and_location_must_be_on_the_site_of_the_target(
    make_wo, machine, other_site, other_line
):
    other_team = teams.save_team(Team(site=other_site, code="EQ-SOU", name="Sousse"))
    with pytest.raises(ValidationError) as error:
        make_wo(asset=machine, team=other_team, location=other_line)
    assert {"team", "location"} <= set(error.value.message_dict)


def test_a_sub_work_order_cannot_have_children(make_wo):
    parent = make_wo()
    child = make_wo(parent=parent)
    with pytest.raises(ValidationError) as error:
        make_wo(parent=child)
    assert "parent" in error.value.message_dict


def test_the_manager_approves_a_draft_directly(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED)
    assert wo.base_state == S.APPROVED
    assert wo.status_history.count() == 2


def test_the_planner_submits_for_approval_and_the_manager_is_notified(
    make_wo, planner_user, manager_user, move
):
    wo = make_wo(user=planner_user)
    with pytest.raises(PermissionDenied):
        move(wo, planner_user, S.APPROVED)
    wo = move(wo, planner_user, S.WAITING_APPROVAL)
    assert wo.base_state == S.WAITING_APPROVAL
    assert Notification.objects.filter(
        recipient=manager_user, event_type="APPROVAL_REQUIRED"
    ).exists()


def test_sending_back_to_draft_needs_a_comment(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.WAITING_APPROVAL)
    draft = WorkOrderStatus.objects.get(organisation=wo.organisation, base_state=S.DRAFT)
    with pytest.raises(ValidationError) as error:
        workflow.apply_transition(wo, to_status=draft, user=manager_user, comment=" ")
    assert "comment" in error.value.message_dict


def test_a_transition_outside_the_workflow_is_refused(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED)
    with pytest.raises(BusinessRuleError) as error:
        move(wo, manager_user, S.CLOSED)
    assert error.value.code == "invalid_transition"


def test_a_cancelled_work_order_is_locked(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.CANCELLED, comment="Doublon")
    assert wo.status_history.order_by("-changed_at").first().comment == "Doublon"
    with pytest.raises(BusinessRuleError) as error:
        orders.update_work_order(wo, expected_version=wo.version, user=manager_user, title="Autre")
    assert error.value.code == "locked"


def test_a_parent_does_not_close_while_a_child_is_open(make_wo, improvement, manager_user, move):
    # Amélioratif : la règle 1 (correctifs, lot 6.2) n'interfère pas avec ce test.
    parent = move(
        make_wo(wo_type=improvement), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED
    )
    make_wo(parent=parent)
    with pytest.raises(BusinessRuleError) as error:
        move(parent, manager_user, S.CLOSED)
    assert error.value.code == "conditions_missing"
    assert error.value.errors["conditions"] == ["Des sous-OT sont encore ouverts."]


def test_closing_resolves_the_original_request(requester, manager_user, machine, move, improvement):
    wr = requests.create_request(user=requester, asset=machine, title="Bruit")
    wo = requests.convert_request(wr, user=manager_user)
    # Requalifié en amélioratif : la clôture d'un correctif (règle 1) est testée au lot 6.2.
    WorkOrder.objects.filter(pk=wo.pk).update(wo_type=improvement)
    move(wo, manager_user, S.IN_PROGRESS, S.COMPLETED, S.CLOSED)
    wr.refresh_from_db()
    assert wr.status == RequestStatus.RESOLVED
    assert Notification.objects.filter(recipient=requester, event_type="WR_STATUS").count() == 2


def test_actual_dates_follow_the_states(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS)
    assert wo.actual_start is not None and wo.actual_end is None
    wo = move(wo, manager_user, S.COMPLETED)
    assert wo.actual_end is not None
    wo = move(wo, manager_user, S.IN_PROGRESS, comment="Fuite revenue")
    assert wo.actual_end is None


def test_converting_an_urgent_stop_as_manager(requester, manager_user, machine):
    wr = requests.create_request(
        user=requester, asset=machine, title="Fuite", urgency="URGENT", production_stopped=True
    )
    wo = requests.convert_request(wr, user=manager_user)
    wr.refresh_from_db()
    assert (wo.base_state, wo.priority, wo.wo_type.system_category) == (
        S.APPROVED,
        1,
        "CORRECTIVE",
    )
    assert wo.production_stopped and wo.downtime_start == wr.requested_at
    assert (wr.status, wr.work_order) == (RequestStatus.CONVERTED, wo)


def test_converting_as_planner_waits_for_approval(requester, planner_user, machine):
    wr = requests.create_request(user=requester, asset=machine, title="Bruit", urgency="LOW")
    wo = requests.convert_request(wr, user=planner_user, title="Bruit au démarrage")
    assert (wo.base_state, wo.priority, wo.title) == (S.WAITING_APPROVAL, 4, "Bruit au démarrage")


def test_a_stale_version_is_refused(make_wo, manager_user):
    wo = make_wo()
    orders.update_work_order(wo, expected_version=wo.version, user=manager_user, priority=2)
    with pytest.raises(StaleVersionError):
        orders.update_work_order(wo, expected_version=1, user=manager_user, priority=1)


def test_a_used_status_cannot_be_deleted(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED, S.PLANNED)
    with pytest.raises(BusinessRuleError) as error:
        workflow.delete_status(wo.status)
    assert error.value.code == "in_use"


def test_execution_rights_depend_on_the_work_order(
    make_wo,
    technician,
    technician_user,
    other_technician_user,
    team,
    team_leader_user,
    make_member,
    site,
    other_site,
):
    wo = make_wo(lead_employee=technician)
    assert has_wo_perm(technician_user, "work.execute_workorder", wo)
    assert not has_wo_perm(other_technician_user, "work.execute_workorder", wo)
    team_wo = make_wo(team=team)
    assert has_wo_perm(team_leader_user, "work.execute_workorder", team_wo)
    other_leader = make_member("team_leader", site)
    assert not has_wo_perm(other_leader, "work.execute_workorder", team_wo)
    assert not has_wo_perm(technician_user, "work.approve_workorder", wo)
