from datetime import timedelta

import pytest
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import LookupValue
from apps.work.models import BaseState, LotoStep, WorkPermit
from apps.work.services import safety

pytestmark = pytest.mark.django_db
S = BaseState


def lock(wo, user, point, phase="LOCK", energy="ELECTRICAL"):
    return safety.save_loto_step(
        LotoStep(work_order=wo, phase=phase, isolation_point=point, energy_type=energy), user=user
    )


@pytest.fixture
def loto_wo(make_wo, manager_user, move):
    return move(make_wo(requires_loto=True), manager_user, S.APPROVED)


def test_lockout_without_steps_blocks_the_start(loto_wo, manager_user, move):
    with pytest.raises(BusinessRuleError) as error:
        move(loto_wo, manager_user, S.IN_PROGRESS)
    assert error.value.errors["conditions"] == ["Ajoutez les étapes de consignation."]


def test_the_remaining_isolation_point_is_named(loto_wo, manager_user, move):
    done = lock(loto_wo, manager_user, "Sectionneur Q1")
    lock(loto_wo, manager_user, "Vanne V3", energy="HYDRAULIC")
    safety.complete_loto_step(done, user=manager_user)
    with pytest.raises(BusinessRuleError) as error:
        move(loto_wo, manager_user, S.IN_PROGRESS)
    assert error.value.errors["conditions"] == ["Consignation à faire : Vanne V3"]


def test_a_complete_lockout_allows_the_start_from_waiting_parts(make_wo, manager_user, move):
    wo = move(make_wo(requires_loto=True), manager_user, S.APPROVED, S.WAITING_PARTS)
    safety.complete_loto_step(lock(wo, manager_user, "Sectionneur Q1"), user=manager_user)
    assert move(wo, manager_user, S.IN_PROGRESS).base_state == S.IN_PROGRESS


def test_unlocking_waits_for_every_lock(loto_wo, manager_user, move):
    safety.complete_loto_step(lock(loto_wo, manager_user, "Sectionneur Q1"), user=manager_user)
    wo = move(loto_wo, manager_user, S.IN_PROGRESS)
    lock(wo, manager_user, "Sectionneur Q2")
    unlock = lock(wo, manager_user, "Sectionneur Q1", phase="UNLOCK")
    with pytest.raises(BusinessRuleError) as error:
        safety.complete_loto_step(unlock, user=manager_user)
    assert error.value.code == "lock_first"


def test_completion_waits_for_the_unlocking(loto_wo, manager_user, move):
    safety.complete_loto_step(lock(loto_wo, manager_user, "Sectionneur Q1"), user=manager_user)
    wo = move(loto_wo, manager_user, S.IN_PROGRESS)
    unlock = lock(wo, manager_user, "Sectionneur Q1", phase="UNLOCK")
    with pytest.raises(BusinessRuleError) as error:
        move(wo, manager_user, S.COMPLETED)
    assert error.value.code == "conditions_missing"
    safety.complete_loto_step(unlock, user=manager_user)
    assert move(wo, manager_user, S.COMPLETED).base_state == S.COMPLETED


def test_resuming_needs_a_new_lockout(loto_wo, manager_user, move):
    first = lock(loto_wo, manager_user, "Sectionneur Q1")
    safety.complete_loto_step(first, user=manager_user)
    wo = move(loto_wo, manager_user, S.IN_PROGRESS)
    unlock = lock(wo, manager_user, "Sectionneur Q1", phase="UNLOCK")
    safety.complete_loto_step(unlock, user=manager_user)
    wo = move(wo, manager_user, S.COMPLETED)
    with pytest.raises(BusinessRuleError) as error:
        move(wo, manager_user, S.IN_PROGRESS, comment="Fuite revenue")
    assert error.value.errors["conditions"] == ["Consignez à nouveau avant de reprendre."]
    safety.complete_loto_step(first, user=manager_user)
    wo = move(wo, manager_user, S.IN_PROGRESS, comment="Fuite revenue")
    unlock.refresh_from_db()
    assert unlock.done_at is None


def test_a_required_permit_must_be_issued_and_valid(make_wo, manager_user, move):
    wo = move(make_wo(requires_permit=True), manager_user, S.APPROVED)
    permit = safety.save_permit(
        WorkPermit(
            work_order=wo,
            permit_type="HOT_WORK",
            number="PF-001",
            valid_from=timezone.now() - timedelta(days=2),
            valid_to=timezone.now() - timedelta(days=1),
        ),
        user=manager_user,
    )
    with pytest.raises(BusinessRuleError):
        move(wo, manager_user, S.IN_PROGRESS)
    safety.issue_permit(permit, user=manager_user)
    with pytest.raises(BusinessRuleError) as error:  # délivré mais expiré
        move(wo, manager_user, S.IN_PROGRESS)
    assert error.value.errors["conditions"] == ["Un permis de travail délivré et valide est exigé."]
    permit.valid_to = timezone.now() + timedelta(hours=8)
    safety.save_permit(permit, user=manager_user)
    wo = move(wo, manager_user, S.IN_PROGRESS)
    with pytest.raises(BusinessRuleError) as error:
        move(wo, manager_user, S.COMPLETED)
    assert "Fermez les permis de travail." in error.value.errors["conditions"]
    safety.close_permit(permit, user=manager_user)
    assert move(wo, manager_user, S.COMPLETED).base_state == S.COMPLETED


def test_a_check_is_made_by_another_person(loto_wo, manager_user, planner_user):
    step = lock(loto_wo, manager_user, "Sectionneur Q1")
    safety.complete_loto_step(step, user=manager_user)
    with pytest.raises(BusinessRuleError) as error:
        safety.verify_loto_step(step, user=manager_user)
    assert error.value.code == "same_person"
    step = safety.verify_loto_step(step, user=planner_user)
    assert step.verified_by == planner_user


def test_only_the_manager_issues_a_permit(
    api_client, make_wo, manager_user, technician, technician_user
):
    wo = make_wo(requires_permit=True, lead_employee=technician)
    permit = safety.save_permit(
        WorkPermit(
            work_order=wo,
            permit_type="ELECTRICAL",
            number="PE-7",
            valid_from=timezone.now(),
            valid_to=timezone.now() + timedelta(hours=8),
        ),
        user=manager_user,
    )
    url = f"/api/v1/work-orders/{wo.id}/permits/{permit.id}/issue/"
    api_client.force_authenticate(technician_user)
    assert api_client.post(url).status_code == 403
    api_client.force_authenticate(manager_user)
    response = api_client.post(url)
    assert response.status_code == 200, response.json()
    assert (response.json()["status"], response.json()["is_valid_now"]) == ("ISSUED", True)


def test_required_ppe_and_safety_flags_through_the_api(api_client, org, make_wo, manager_user):
    wo = make_wo()
    gloves = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    helmet = LookupValue.objects.get(organisation=org, domain="ppe", code="CASQUE")
    api_client.force_authenticate(manager_user)
    response = api_client.patch(
        f"/api/v1/work-orders/{wo.id}/",
        {
            "version": wo.version,
            "ppe_ids": [str(gloves.id), str(helmet.id)],
            "requires_loto": True,
        },
        format="json",
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    assert {row["label"] for row in body["ppe"]} == {"Gants de protection", "Casque"}
    assert body["requires_loto"] is True
    assert body["loto_done"] == {"lock": "0/0", "unlock": "0/0"}


def test_an_order_without_lockout_or_permit_starts_freely(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS)
    assert wo.base_state == S.IN_PROGRESS
