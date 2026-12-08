"""Lot 22.1 (E77) : une action d'AMDEC devient un plan préventif « en un clic »."""

import pytest
from django.core.exceptions import ValidationError
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.preventive.models import JobPlan, JobPlanStatus, PMPlan
from apps.preventive.services import job_plans
from apps.reliability.models import ActionStatus
from apps.reliability.services import conversion, fmeas

pytestmark = pytest.mark.django_db
ACTION = "Contrôle vibratoire du moteur tous les 3 mois"


def _validated(user, **target):
    fmea = fmeas.create(user=user, title="AMDEC", **target)
    line = fmeas.save_line(
        fmea,
        user=user,
        function="Entraîner",
        failure_mode="Roulement dégradé",
        severity=3,
        occurrence=3,
        detection=3,
        recommended_action=ACTION,
    )
    fmeas.validate(fmea, user=user)
    line.refresh_from_db()
    return fmea, line


def test_converts_line_into_active_job_plan_and_pm_plan(machine, methods):
    fmea, line = _validated(methods, asset=machine)
    plan = conversion.to_pm_plan(line, user=methods, interval_value=3, interval_unit="MONTH")
    assert plan.asset == machine and plan.site_id == machine.site_id
    assert plan.code == "PM-PR-400-A1" and plan.wo_type.code == "PREV"
    assert plan.job_plan.status == JobPlanStatus.ACTIVE
    assert plan.job_plan.code == f"{fmea.code}-L1"
    assert [task.description for task in plan.job_plan.tasks.all()] == [ACTION]
    (trigger,) = plan.triggers.all()
    assert (trigger.trigger_type, trigger.interval_value, trigger.interval_unit) == (
        "TIME",
        3,
        "MONTH",
    )
    line.refresh_from_db()
    assert line.pm_plan == plan and line.action_status == ActionStatus.DONE


def test_second_conversion_refused(machine, methods):
    _fmea, line = _validated(methods, asset=machine)
    conversion.to_pm_plan(line, user=methods)
    line.refresh_from_db()
    with pytest.raises(BusinessRuleError):
        conversion.to_pm_plan(line, user=methods)


def test_conversion_needs_preventive_rights_on_site(machine, methods, team_leader_user):
    _fmea, line = _validated(methods, asset=machine)
    with pytest.raises(PermissionDenied):
        conversion.to_pm_plan(line, user=team_leader_user)
    assert not PMPlan.objects.exists()


def test_generic_fmea_needs_an_asset_of_its_class(machine, component, motor_type, methods):
    _fmea, line = _validated(methods, asset_class=motor_type)
    with pytest.raises(ValidationError):
        conversion.to_pm_plan(line, user=methods)
    with pytest.raises(ValidationError):
        conversion.to_pm_plan(line, user=methods, asset=machine)
    plan = conversion.to_pm_plan(line, user=methods, asset=component)
    assert plan.asset == component


def test_existing_active_job_plan_can_be_reused(org, machine, methods):
    existing = job_plans.save_job_plan(
        JobPlan(organisation=org, code="GM-VIB", name="Analyse vibratoire"),
        tasks=[{"description": "Mesurer les vibrations"}],
        parts=[],
        skills=[],
    )
    job_plans.activate(existing)
    _fmea, line = _validated(methods, asset=machine)
    plan = conversion.to_pm_plan(line, user=methods, job_plan=existing)
    assert plan.job_plan == existing
    assert JobPlan.objects.count() == 1


def test_codes_are_suffixed_when_taken(org, machine, methods):
    fmea, line = _validated(methods, asset=machine)
    JobPlan.objects.create(organisation=org, code=f"{fmea.code}-L1", name="Déjà pris")
    plan = conversion.to_pm_plan(line, user=methods)
    assert plan.job_plan.code == f"{fmea.code}-L1-2"
