"""Règle 13 : une habilitation absente ou expirée retire la personne des intervenants possibles
des OT qui l'exigent ; contrôle bloquant ou avertissement ; forçage justifié et historisé."""

from datetime import date, datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.people.models import Certification, CertificationType, MachineQualification, Skill
from apps.people.services import certifications, skills
from apps.work.models import WorkOrderAssignment
from apps.work.services import labor, requirements

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


@pytest.fixture
def br(org):
    certifications.default_types(org)
    return CertificationType.objects.get(organisation=org, code="BR")


@pytest.fixture
def order(make_wo, br, manager_user):
    work_order = make_wo()
    requirements.set_requirements(
        work_order,
        user=manager_user,
        certification_types=[br],
        skills=[],
        machine_qualification=False,
    )
    return work_order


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


def certify(person, cert_type, expires):
    return Certification.objects.create(
        employee=person,
        certification_type=cert_type,
        obtained_on=date(2024, 1, 1),
        expires_on=expires,
    )


def test_rule_13_blocks_without_certification(order, technician, manager_user, trades):
    with pytest.raises(ValidationError) as error:
        assign(order, technician, manager_user, trades)
    messages = error.value.message_dict["employee"]
    assert any("BR" in message for message in messages)
    assert not WorkOrderAssignment.objects.filter(work_order=order).exists()


def test_rule_13_expired_on_slot_date(order, technician, manager_user, trades, br):
    certify(technician, br, timezone.localdate() + timedelta(days=5))
    assignment, _warnings = assign(order, technician, manager_user, trades)
    assert assignment.check_result == "OK"
    with pytest.raises(ValidationError):
        assign(
            order, technician, manager_user, trades, day=timezone.localdate() + timedelta(days=10)
        )


def test_rule_13_override_needs_reason_and_planner(
    order, technician, manager_user, technician_user, trades
):
    with pytest.raises(ValidationError):
        assign(order, technician, manager_user, trades, reason="   ")
    with pytest.raises(ValidationError) as error:
        assign(order, technician, technician_user, trades, reason="Urgence")
    assert "override_reason" in error.value.message_dict
    assignment, warnings = assign(
        order, technician, manager_user, trades, reason="Seul électricien"
    )
    assert (assignment.check_result, assignment.override_reason, assignment.overridden_by) == (
        "OVERRIDDEN",
        "Seul électricien",
        manager_user,
    )
    assert any("BR" in check for check in assignment.checks)
    assert warnings


def test_rule_13_warn_mode_saves_with_warning(org, order, technician, manager_user, trades):
    org.settings = {**(org.settings or {}), "certification_control": "WARN"}
    org.save()
    assignment, warnings = assign(order, technician, manager_user, trades)
    assert assignment.check_result == "WARNING"
    assert any("BR" in warning for warning in warnings)


def test_rule_13_skill_and_machine_requirements(
    org, make_wo, technician, manager_user, trades, machine
):
    variators = skills.save_skill(Skill(organisation=org, code="VAR", name="Variateurs"))
    work_order = make_wo()
    requirements.set_requirements(
        work_order,
        user=manager_user,
        certification_types=[],
        skills=[(variators, 3)],
        machine_qualification=True,
    )
    with pytest.raises(ValidationError) as error:
        assign(work_order, technician, manager_user, trades)
    messages = " ".join(error.value.message_dict["employee"])
    assert "Variateurs" in messages and machine.code in messages
    skills.set_level(technician, variators, 3)
    MachineQualification.objects.create(
        employee=technician, asset=machine, level="AUTHORIZED", trained_on=date(2026, 1, 5)
    )
    assignment, _warnings = assign(work_order, technician, manager_user, trades)
    assert assignment.check_result == "OK"


def test_rule_13_new_employee_rechecks(
    order, technician, other_technician, manager_user, trades, br
):
    certify(technician, br, None)
    assignment, _warnings = assign(order, technician, manager_user, trades)
    assignment.employee = other_technician
    with pytest.raises(ValidationError):
        labor.save_assignment(assignment, user=manager_user)


def test_no_requirement_is_ok(make_wo, technician, manager_user, trades):
    assignment, warnings = assign(make_wo(), technician, manager_user, trades)
    assert (assignment.check_result, assignment.checks, warnings) == ("OK", [], [])
