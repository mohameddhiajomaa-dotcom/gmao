import base64
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Document
from apps.work.models import BaseState, FailureCode
from apps.work.services import closure, failures, labor

pytestmark = pytest.mark.django_db
S = BaseState
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def codes(org, *values):
    return [FailureCode.objects.get(organisation=org, code=value) for value in values]


def chain(org):
    cls, problem, cause, remedy = codes(org, "MEC", "MEC-FUI", "MEC-FUI-C1", "MEC-FUI-C1-R1")
    return {
        "failure_class": cls,
        "failure_problem": problem,
        "failure_cause": cause,
        "failure_remedy": remedy,
    }


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(
        make_wo(lead_employee=technician, production_stopped=True),
        manager_user,
        S.APPROVED,
        S.IN_PROGRESS,
    )


def log_hours(wo, user, employee):
    labor.add_time_entry(
        wo,
        user=user,
        employee=employee,
        started_at=timezone.now() - timedelta(hours=3),
        hours=Decimal("2"),
    )


def test_rule_01_lists_everything_missing(started, manager_user, move):
    wo = move(started, manager_user, S.COMPLETED)
    with pytest.raises(BusinessRuleError) as error:
        move(wo, manager_user, S.CLOSED)
    assert error.value.code == "conditions_missing"
    assert error.value.errors["conditions"] == [
        "Codes de défaillance (classe, problème, cause, remède)",
        "Heures réelles (au moins un pointage terminé)",
        "Temps d'arrêt (début et fin)",
        "Rapport d'intervention",
        "Signature",
    ]


def test_rule_01_downtime_only_if_production_stopped(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED)
    keys = [row["key"] for row in closure.closure_check(wo) if not row["ok"]]
    assert keys == ["codes", "hours", "report", "signature"]


def test_rule_01_needs_a_finished_time_entry(started, technician_user):
    labor.start_timer(started, user=technician_user)
    hours = next(row for row in closure.closure_check(started) if row["key"] == "hours")
    assert hours["ok"] is False


def test_rule_01_closes_a_complete_corrective(
    org, started, manager_user, technician_user, technician, move
):
    log_hours(started, manager_user, technician)
    now = timezone.now()
    from apps.work.services import orders

    orders.update_downtime(
        started,
        user=manager_user,
        production_stopped=True,
        downtime_start=now - timedelta(hours=5),
        downtime_end=now - timedelta(hours=1),
    )
    wo = move(started, manager_user, S.COMPLETED)
    wo, _cleared = closure.save_closure(
        wo,
        user=technician_user,
        expected_version=wo.version,
        completion_report="Joints du vérin remplacés, essai à vide correct.",
        **chain(org),
    )
    closure.sign(wo, user=technician_user, name="Amine Mansour", image=PNG)
    wo = move(wo, manager_user, S.CLOSED)
    assert wo.base_state == S.CLOSED
    assert all(row["ok"] for row in closure.closure_check(wo))


def test_rule_01_does_not_apply_to_an_improvement(make_wo, improvement, manager_user, move):
    wo = move(make_wo(wo_type=improvement), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED)
    assert closure.closure_check(wo) == []
    assert move(wo, manager_user, S.CLOSED).base_state == S.CLOSED


def test_an_incoherent_chain_is_refused_field_by_field(org, started, manager_user):
    data = chain(org)
    data["failure_problem"] = codes(org, "ELE-DIS")[0]
    with pytest.raises(ValidationError) as error:
        closure.save_closure(started, user=manager_user, expected_version=started.version, **data)
    assert "failure_problem" in error.value.message_dict


def test_the_failed_component_belongs_to_the_machine(
    started, manager_user, other_machine, component
):
    with pytest.raises(ValidationError) as error:
        closure.save_closure(
            started,
            user=manager_user,
            expected_version=started.version,
            failed_component=other_machine,
        )
    assert "failed_component" in error.value.message_dict
    wo, _ = closure.save_closure(
        started, user=manager_user, expected_version=started.version, failed_component=component
    )
    assert wo.failed_component == component


def test_signing_needs_a_completed_png(started, manager_user, move):
    with pytest.raises(BusinessRuleError) as error:
        closure.sign(started, user=manager_user, name="Karim Trabelsi", image=PNG)
    assert error.value.code == "not_completed"
    wo = move(started, manager_user, S.COMPLETED)
    with pytest.raises(ValidationError) as error:
        closure.sign(wo, user=manager_user, name="Karim Trabelsi", image=b"GIF89a....")
    assert "image" in error.value.message_dict
    wo = closure.sign(wo, user=manager_user, name="Karim Trabelsi", image=PNG)
    assert (wo.signed_by_name, wo.signed_at is not None) == ("Karim Trabelsi", True)
    assert wo.signature_document.kind == "SIGNATURE"


def test_changing_the_report_after_signing_clears_the_signature(started, manager_user, move):
    wo = move(started, manager_user, S.COMPLETED)
    wo, _ = closure.save_closure(
        wo, user=manager_user, expected_version=wo.version, completion_report="Premier rapport"
    )
    wo = closure.sign(wo, user=manager_user, name="Karim Trabelsi", image=PNG)
    document = wo.signature_document
    wo, cleared = closure.save_closure(
        wo, user=manager_user, expected_version=wo.version, completion_report="Rapport corrigé"
    )
    assert cleared is True
    assert (wo.signed_at, wo.signature_document) == (None, None)
    assert not Document.objects.filter(pk=document.pk).exists()


def test_a_used_failure_code_cannot_be_deleted(org, started, manager_user):
    closure.save_closure(started, user=manager_user, expected_version=started.version, **chain(org))
    with pytest.raises(BusinessRuleError) as error:
        failures.delete_failure_code(codes(org, "MEC-FUI-C1-R1")[0])
    assert error.value.code == "in_use"


def test_closure_check_and_signing_through_the_api(
    api_client, org, started, manager_user, move, make_member, site, technician_user
):
    api_client.force_authenticate(make_member("storekeeper", site))
    rows = api_client.get(f"/api/v1/work-orders/{started.id}/closure-check/").json()
    assert [row["key"] for row in rows] == ["codes", "hours", "downtime", "report", "signature"]
    wo = move(started, manager_user, S.COMPLETED)
    api_client.force_authenticate(technician_user)
    data = chain(org)
    response = api_client.patch(
        f"/api/v1/work-orders/{wo.id}/closure/",
        {
            "version": wo.version,
            "completion_report": "Joints remplacés",
            **{key: str(value.id) for key, value in data.items()},
        },
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["failure_remedy_label"] == "Remplacement du joint"
    image = "data:image/png;base64," + base64.b64encode(PNG).decode()
    signed = api_client.post(
        f"/api/v1/work-orders/{wo.id}/sign/",
        {"name": "Amine Mansour", "image": image},
        format="json",
    )
    assert signed.status_code == 200, signed.json()
    assert signed.json()["signed_by_name"] == "Amine Mansour"
    assert signed.json()["signature_url"].endswith("/download/")
