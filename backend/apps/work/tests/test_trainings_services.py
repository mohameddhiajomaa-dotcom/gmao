"""Lot 24.1 (E79) : services des formations — inscriptions, règle 20, plan de formation."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import PermissionDenied, ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.people.models import (
    Certification,
    CertificationType,
    EmployeeSkill,
    Skill,
    TargetSkillLevel,
    Training,
    TrainingBudget,
    TrainingStatus,
)
from apps.people.services import certifications, skills, trainings

pytestmark = pytest.mark.django_db


@pytest.fixture
def hr(make_member, site):
    return make_member("hr", site)


@pytest.fixture
def hydraulics(org, trades):
    return Skill.objects.create(
        organisation=org, trade=trades["MEC"], code="HYD", name="Hydraulique"
    )


@pytest.fixture
def br(org):
    certifications.default_types(org)
    return CertificationType.objects.get(organisation=org, code="BR")


def new_training(site, actor, **fields):
    data = {
        "organisation": site.organisation,
        "site": site,
        "title": "Hydraulique industrielle",
        "plan_year": 2026,
        "starts_on": date(2026, 3, 2),
        "duration_hours": Decimal(14),
        "cost": Decimal("1200.000"),
    }
    data.update(fields)
    return trainings.save_training(Training(**data), actor=actor)


def done_with(site, hr, people, **fields):
    training = new_training(site, hr, **fields)
    rows = trainings.add_participants(training, people, actor=hr)
    trainings.complete(training, actor=hr)
    return training, rows


def test_rule_20_raises_skill_to_target_never_lowers(
    site, hr, technician, other_technician, hydraulics
):
    skills.set_level(other_technician, hydraulics, 4)
    training, (first, second) = done_with(
        site, hr, [technician, other_technician], skill=hydraulics, target_level=3
    )
    trainings.validate(first, actor=hr, result="PASSED", evaluation=4)
    row = EmployeeSkill.objects.get(employee=technician, skill=hydraulics)
    assert (row.level, row.assessed_on, row.assessed_by) == (3, date(2026, 3, 2), hr)
    assert first.applied == "Hydraulique 0 → 3" and first.validated_by == hr
    trainings.validate(second, actor=hr, result="PASSED")
    assert EmployeeSkill.objects.get(employee=other_technician, skill=hydraulics).level == 4
    assert "déjà atteint" in second.applied
    with pytest.raises(BusinessRuleError):
        trainings.validate(first, actor=hr, result="FAILED")


def test_failed_or_attended_changes_nothing(site, hr, technician, hydraulics, br):
    training, (row,) = done_with(
        site, hr, [technician], skill=hydraulics, target_level=2, certification_type=br
    )
    trainings.validate(row, actor=hr, result="FAILED", comment="Absent au test pratique")
    assert not EmployeeSkill.objects.filter(employee=technician).exists()
    assert not Certification.objects.filter(employee=technician).exists()
    assert row.applied == "" and row.result == "FAILED"


def test_passed_creates_certification_even_when_one_is_valid(site, hr, technician, br):
    Certification.objects.create(
        employee=technician,
        certification_type=br,
        obtained_on=date(2025, 1, 10),
        expires_on=date(2028, 1, 10),
    )
    training, (row,) = done_with(
        site, hr, [technician], certification_type=br, ends_on=date(2026, 3, 4)
    )
    trainings.validate(row, actor=hr, result="PASSED")
    latest = Certification.objects.filter(employee=technician).order_by("-obtained_on").first()
    assert latest.obtained_on == date(2026, 3, 4) and latest.expires_on is not None
    assert row.applied.startswith("BR jusqu'au")


def test_guards(site, other_site, hr, technician, make_employee, technician_user):
    training = new_training(site, hr, starts_on=date.today() + timedelta(days=10))
    stranger = make_employee("M0099", "Sami", "Ferchichi", site=other_site)
    with pytest.raises(ValidationError):
        trainings.add_participants(training, [stranger], actor=hr)
    (row,) = trainings.add_participants(training, [technician], actor=hr)
    assert trainings.add_participants(training, [technician], actor=hr) == []
    with pytest.raises(BusinessRuleError):
        trainings.validate(row, actor=hr, result="PASSED")
    with pytest.raises(BusinessRuleError):
        trainings.complete(training, actor=hr)
    with pytest.raises(PermissionDenied):
        trainings.cancel(training, actor=technician_user)
    trainings.cancel(training, actor=hr)
    assert training.status == TrainingStatus.CANCELLED
    with pytest.raises(BusinessRuleError):
        trainings.add_participants(training, [technician], actor=hr)
    with pytest.raises(ValidationError):
        new_training(site, hr, skill=None, target_level=3)


def test_plan_needs_coverage_and_budget(
    site, hr, technician, other_technician, tech_title, hydraulics
):
    TargetSkillLevel.objects.create(job_title=tech_title, skill=hydraulics, target_level=3)
    skills.set_level(other_technician, hydraulics, 2)
    TrainingBudget.objects.create(
        organisation=site.organisation, site=site, year=2026, amount=Decimal("5000")
    )
    planned = new_training(site, hr, skill=hydraulics, target_level=3, starts_on=date(2026, 12, 7))
    trainings.add_participants(planned, [technician], actor=hr)
    cancelled = new_training(site, hr, title="Annulée", cost=Decimal("900"))
    trainings.cancel(cancelled, actor=hr)
    result = trainings.plan(site_ids=[site.pk], year=2026, people=[technician, other_technician])
    needs = {(row["employee"].pk, row["skill"].pk): row for row in result["needs"]}
    assert needs[(technician.pk, hydraulics.pk)]["covered"] is True
    assert needs[(other_technician.pk, hydraulics.pk)]["covered"] is False
    assert needs[(other_technician.pk, hydraulics.pk)]["level"] == 2
    assert (result["budget"], result["committed"]) == (Decimal("5000.000"), Decimal("1200.000"))
    assert result["remaining"] == Decimal("3800.000")
