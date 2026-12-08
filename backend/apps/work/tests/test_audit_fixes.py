"""Défauts reportés corrigés (audit du 2026-11-17) : OT, sécurité, clôture, exigences."""

from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError

from apps.assets.models import Asset
from apps.assets.services import assets as asset_services
from apps.assets.services import templates as template_services
from apps.common.exceptions import BusinessRuleError
from apps.core.models import NumberingSequence
from apps.people.models import CertificationType
from apps.people.services import certifications
from apps.work.models import BaseState as S
from apps.work.models import LotoStep, WorkOrderAssignment
from apps.work.services import closure, labor, requirements, safety
from apps.work.tests.test_closure import PNG

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


def decommission(machine):
    Asset.objects.filter(pk=machine.pk).update(status="DECOMMISSIONED")
    machine.refresh_from_db()
    return machine


def test_19_a_decommissioned_machine_is_read_only(machine, manager_user):
    decommission(machine)
    with pytest.raises(BusinessRuleError):
        asset_services.update_asset(
            machine, expected_version=machine.version, user=manager_user, name="Autre nom"
        )


def test_50_no_work_order_on_a_decommissioned_machine(make_wo, machine):
    decommission(machine)
    with pytest.raises(ValidationError) as error:
        make_wo()
    assert "asset" in error.value.message_dict


def test_54_no_loto_verification_on_a_cancelled_order(make_wo, manager_user, planner_user, move):
    order = move(make_wo(requires_loto=True), manager_user, S.APPROVED)
    step = safety.save_loto_step(
        LotoStep(work_order=order, phase="LOCK", isolation_point="Q1", energy_type="ELECTRICAL"),
        user=manager_user,
    )
    safety.complete_loto_step(step, user=manager_user)
    move(order, manager_user, S.CANCELLED)
    step.refresh_from_db()
    with pytest.raises(BusinessRuleError):
        safety.verify_loto_step(step, user=planner_user)


def test_55_resuming_clears_the_signature(make_wo, manager_user, move):
    order = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED)
    order = closure.sign(order, user=manager_user, name="Karim Trabelsi", image=PNG)
    assert order.signed_at is not None
    order = move(order, manager_user, S.IN_PROGRESS)
    order.refresh_from_db()
    assert (order.signed_at, order.signed_by_name, order.signature_document) == (None, "", None)


def test_121_new_requirements_recheck_the_assignments(
    make_wo, manager_user, move, trades, technician, org
):
    order = move(make_wo(), manager_user, S.APPROVED)
    assignment, _warnings = labor.save_assignment(
        WorkOrderAssignment(
            work_order=order,
            trade=trades["MEC"],
            employee=technician,
            planned_hours=Decimal(2),
            scheduled_start=datetime(2026, 11, 24, 8, tzinfo=TUNIS),
            scheduled_end=datetime(2026, 11, 24, 10, tzinfo=TUNIS),
        ),
        user=manager_user,
    )
    assert assignment.check_result == "OK"
    certifications.default_types(org)
    b2v = CertificationType.objects.get(organisation=org, code="B2V")
    requirements.set_requirements(
        order, user=manager_user, certification_types=[b2v], skills=[], machine_qualification=False
    )
    assignment.refresh_from_db()
    assert assignment.check_result == "WARNING"
    assert assignment.checks


def test_10_site_token_in_work_order_numbers(make_wo, org, site):
    NumberingSequence.objects.filter(organisation=org, object_type="WO").update(
        pattern="OT-{SITE}-{SEQ:4}"
    )
    assert make_wo().code == f"OT-{site.code}-0001"


def test_37_reading_a_template_bom_line_needs_the_catalogue(
    api_client, make_custom_member, org, press, motor
):
    template = template_services.create_template(
        organisation=org, asset_class=press, code="MDL", name="Modèle"
    )
    line = template_services.add_bom_line(template, item=motor, installed_quantity=Decimal(1))
    user = make_custom_member("assets.view_machinetemplate")
    api_client.force_authenticate(user)
    response = api_client.get(f"/api/v1/machine-templates/{template.pk}/bom/{line.pk}/")
    assert response.status_code == 403
