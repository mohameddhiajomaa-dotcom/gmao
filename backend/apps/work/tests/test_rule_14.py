"""Règle 14 (lot 23.1, E78) : un intervenant externe sans accueil sécurité valide ne peut pas être
affecté à un OT — dans les deux modes de la règle 13, sans forçage possible. Période
d'intervention et plan de prévention : manques de la règle 13 (selon le mode)."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import Company
from apps.people.models import ExternalWorkerProfile, SafetyInduction
from apps.work.models import WorkOrderAssignment
from apps.work.services import labor, requirements

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


@pytest.fixture
def external(org, make_employee):
    company = Company.objects.create(
        organisation=org, code="TI-09", name="Hydraulique SA", types=[]
    )
    return make_employee(
        "X0001", "Tarek", "Jaziri", contract_type="SUBCONTRACTOR", employer_company=company
    )


def assign(work_order, employee, user, trades, *, day=None, reason=""):
    start = (
        datetime.combine(day, datetime.min.time(), tzinfo=TUNIS).replace(hour=8) if day else None
    )
    return labor.save_assignment(
        WorkOrderAssignment(
            work_order=work_order,
            trade=trades["MEC"],
            employee=employee,
            planned_hours=Decimal(4),
            scheduled_start=start,
            scheduled_end=start + timedelta(hours=4) if start else None,
        ),
        user=user,
        override_reason=reason,
    )


def induct(person, site, *, until):
    return SafetyInduction.objects.create(
        employee=person, site=site, completed_on=date(2024, 1, 1), valid_until=until
    )


def set_mode(org, mode):
    org.settings = {**(org.settings or {}), "certification_control": mode}
    org.save(update_fields=["settings"])


@pytest.mark.parametrize("mode", ["BLOCK", "WARN"])
def test_external_without_induction_refused_in_block_and_warn(
    org, make_wo, external, planner_user, trades, mode
):
    set_mode(org, mode)
    with pytest.raises(ValidationError) as error:
        assign(make_wo(), external, planner_user, trades)
    assert any("règle 14" in message for message in error.value.message_dict["employee"])
    assert not WorkOrderAssignment.objects.exists()


def test_override_reason_does_not_unlock_rule_14(make_wo, external, planner_user, trades):
    with pytest.raises(ValidationError):
        assign(make_wo(), external, planner_user, trades, reason="Urgence, accueil prévu demain")


def test_induction_on_another_site_refused(make_wo, external, other_site, planner_user, trades):
    induct(external, other_site, until=timezone.localdate() + timedelta(days=200))
    with pytest.raises(ValidationError):
        assign(make_wo(), external, planner_user, trades)


def test_induction_checked_at_slot_date(make_wo, external, site, planner_user, trades):
    induct(external, site, until=timezone.localdate() + timedelta(days=5))
    assignment, _warnings = assign(make_wo(), external, planner_user, trades)
    assert assignment.check_result == "OK"
    with pytest.raises(ValidationError):
        assign(
            make_wo(),
            external,
            planner_user,
            trades,
            day=timezone.localdate() + timedelta(days=10),
        )


def test_internal_staff_not_concerned(make_wo, technician, planner_user, trades):
    assignment, _warnings = assign(make_wo(), technician, planner_user, trades)
    assert assignment.check_result == "OK"


def test_period_and_plan_are_mode_controlled(org, make_wo, external, site, planner_user, trades):
    induct(external, site, until=timezone.localdate() + timedelta(days=200))
    ExternalWorkerProfile.objects.create(
        employee=external,
        prevention_plan_ref="PP-14",
        prevention_plan_valid_until=timezone.localdate() - timedelta(days=1),
        intervention_start=timezone.localdate() - timedelta(days=30),
        intervention_end=timezone.localdate() - timedelta(days=2),
    )
    with pytest.raises(ValidationError):
        assign(make_wo(), external, planner_user, trades)
    assignment, _warnings = assign(make_wo(), external, planner_user, trades, reason="Validé HSE")
    assert assignment.check_result == "OVERRIDDEN"
    kinds = [
        kind
        for kind, _m in requirements.check_assignment_detailed(
            make_wo(), external, timezone.localdate()
        )
    ]
    assert kinds == ["PERIOD", "PREVENTION_PLAN"]
    set_mode(org, "WARN")
    warned, _warnings = assign(make_wo(), external, planner_user, trades)
    assert warned.check_result == "WARNING"


def test_candidates_flag_missing_induction(make_wo, external):
    kinds = [
        kind
        for kind, _message in requirements.check_assignment_detailed(
            make_wo(), external, timezone.localdate()
        )
    ]
    assert "INDUCTION" in kinds
