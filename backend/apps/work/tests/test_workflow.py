from importlib import import_module

import pytest
from django.apps import apps as django_apps
from django.core.exceptions import ValidationError

from apps.core.models import LookupValue
from apps.work.models import BaseState, WorkOrderStatus, WorkOrderTransition
from apps.work.services import workflow

pytestmark = pytest.mark.django_db

STATUSES = "/api/v1/work-order-statuses/"
TRANSITIONS = "/api/v1/work-order-transitions/"


def _pairs(org):
    return {
        (t.from_status.base_state, t.to_status.base_state): t
        for t in WorkOrderTransition.objects.filter(organisation=org).select_related(
            "from_status", "to_status"
        )
    }


def test_a_new_organisation_gets_the_default_workflow(org):
    statuses = WorkOrderStatus.objects.filter(organisation=org).order_by("rank")
    assert [s.base_state for s in statuses] == list(BaseState.values)
    assert [s.code for s in statuses if s.is_initial] == ["DRAFT"]
    pairs = _pairs(org)
    assert len(pairs) == 20
    assert pairs[("DRAFT", "APPROVED")].required_permission == "work.approve_workorder"
    assert pairs[("WAITING_APPROVAL", "DRAFT")].comment_required is True
    assert pairs[("COMPLETED", "CLOSED")].required_permission == "work.close_workorder"
    assert pairs[("PLANNED", "CANCELLED")].comment_required is True
    assert ("APPROVED", "CLOSED") not in pairs


def test_ensure_workflow_is_idempotent(org):
    workflow.ensure_workflow(org)
    assert WorkOrderStatus.objects.filter(organisation=org).count() == 9
    assert WorkOrderTransition.objects.filter(organisation=org).count() == 20


def test_the_seven_wo_types_of_the_spec_and_the_repair_type(org):
    values = LookupValue.objects.filter(organisation=org, domain="wo_type").order_by("rank")
    assert [(v.code, v.system_category) for v in values] == [
        ("CORR", "CORRECTIVE"),
        ("PREV", "PREVENTIVE_TIME"),
        ("PCOND", "PREVENTIVE_CONDITION"),
        ("PRED", "PREDICTIVE"),
        ("AMEL", "IMPROVEMENT"),
        ("REGL", "REGULATORY"),
        ("SECU", "SAFETY"),
        ("REPA", "REPAIR"),  # lot 20.2 (E75) : réparation de pièce
    ]


def test_the_migration_maps_the_old_wo_type_categories(org):
    LookupValue.all_objects.filter(organisation=org, domain="wo_type").hard_delete()
    LookupValue.objects.create(
        organisation=org,
        domain="wo_type",
        code="PREV",
        label_fr="Préventif",
        system_category="PREVENTIVE",
    )
    LookupValue.objects.create(
        organisation=org,
        domain="wo_type",
        code="INSP",
        label_fr="Inspection",
        system_category="INSPECTION",
    )
    migration = import_module("apps.core.migrations.0017_wo_type_categories")
    migration.forward(django_apps, None)
    values = {
        v.code: (v.system_category, v.label_fr)
        for v in LookupValue.all_objects.filter(organisation=org, domain="wo_type")
    }
    assert values == {
        "PREV": ("PREVENTIVE_TIME", "Préventif systématique"),
        "REGL": ("REGULATORY", "Réglementaire"),
    }


def test_a_second_initial_status_is_refused(org):
    planned = WorkOrderStatus.objects.get(organisation=org, code="PLANNED")
    planned.is_initial = True
    with pytest.raises(ValidationError) as error:
        workflow.save_status(planned)
    assert "is_initial" in error.value.message_dict


def test_a_status_colour_must_be_hexadecimal(org):
    planned = WorkOrderStatus.objects.get(organisation=org, code="PLANNED")
    planned.color = "blue"
    with pytest.raises(ValidationError) as error:
        workflow.save_status(planned)
    assert "color" in error.value.message_dict


def test_the_maintenance_manager_renames_a_status(api_client, make_member, org):
    api_client.force_authenticate(make_member("maintenance_manager"))
    planned = WorkOrderStatus.objects.get(organisation=org, code="PLANNED")
    response = api_client.patch(f"{STATUSES}{planned.id}/", {"label_fr": "Programmé"})
    assert response.status_code == 200, response.json()
    assert response.json()["label"] == "Programmé"
    assert response.json()["base_state"] == "PLANNED"


def test_the_base_state_of_a_status_does_not_change(api_client, admin, org):
    api_client.force_authenticate(admin)
    planned = WorkOrderStatus.objects.get(organisation=org, code="PLANNED")
    api_client.patch(f"{STATUSES}{planned.id}/", {"base_state": "CLOSED"})
    planned.refresh_from_db()
    assert planned.base_state == "PLANNED"


def test_the_technician_reads_the_workflow_without_changing_it(api_client, make_member, org):
    technician = make_member("technician")
    api_client.force_authenticate(technician)
    listed = api_client.get(STATUSES)
    assert listed.status_code == 200
    assert listed.json()["count"] == 9
    planned = WorkOrderStatus.objects.get(organisation=org, code="PLANNED")
    assert api_client.patch(f"{STATUSES}{planned.id}/", {"label_fr": "X"}).status_code == 403
    transitions = api_client.get(TRANSITIONS, {"from_status": str(planned.id)})
    assert transitions.status_code == 200
    assert {row["required_permission"] for row in transitions.json()["results"]} == {
        "work.execute_workorder",
        "work.cancel_workorder",
    }


def test_a_transition_requires_a_known_permission(api_client, admin, org):
    api_client.force_authenticate(admin)
    draft = WorkOrderStatus.objects.get(organisation=org, code="DRAFT")
    closed = WorkOrderStatus.objects.get(organisation=org, code="CLOSED")
    response = api_client.post(
        TRANSITIONS,
        {"from_status": str(draft.id), "to_status": str(closed.id), "required_permission": "x.y"},
        format="json",
    )
    assert response.status_code == 400
    assert "required_permission" in response.json()["errors"]


def test_a_requester_does_not_read_the_workflow(api_client, make_member):
    api_client.force_authenticate(make_member("requester"))
    assert api_client.get(STATUSES).status_code == 403
