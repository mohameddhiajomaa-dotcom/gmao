"""Bloc 1 : symptômes, synonymes et défaillances « à classer » (2026-11-17)."""

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import LookupValue
from apps.work.models import BaseState as S
from apps.work.models import FailureCode
from apps.work.services import closure, failures, requests

pytestmark = pytest.mark.django_db


def symptom(org, code="FUITE"):
    return LookupValue.objects.get(organisation=org, domain="symptom", code=code)


def code(org, value):
    return FailureCode.objects.get(organisation=org, code=value)


def test_the_symptom_follows_the_request_to_the_work_order(org, requester, manager_user, machine):
    request = requests.create_request(
        user=requester, asset=machine, title="Huile au sol", symptom=symptom(org)
    )
    work_order = requests.convert_request(request, user=manager_user)
    assert (request.symptom, work_order.symptom) == (symptom(org), symptom(org))


def test_a_symptom_of_another_list_is_refused(org, requester, machine):
    other = LookupValue.objects.filter(organisation=org, domain="wo_type").first()
    with pytest.raises(ValidationError) as error:
        requests.create_request(user=requester, asset=machine, title="Huile", symptom=other)
    assert "symptom" in error.value.message_dict


def test_a_failure_to_classify_satisfies_rule_1_with_an_observation(
    org, make_wo, manager_user, move
):
    order = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED)
    order, _cleared = closure.save_closure(
        order,
        user=manager_user,
        expected_version=order.version,
        failure_class=code(org, "MEC"),
        failure_to_classify=True,
        failure_observed="",
    )
    codes = next(row for row in closure.closure_check(order) if row["key"] == "codes")
    assert not codes["ok"]
    order, _cleared = closure.save_closure(
        order,
        user=manager_user,
        expected_version=order.version,
        failure_observed="Dégagement d'huile au vérin",
    )
    codes = next(row for row in closure.closure_check(order) if row["key"] == "codes")
    assert codes["ok"]
    assert (order.failure_problem, order.failure_cause, order.failure_remedy) == (None, None, None)


def test_synonyms_are_cleaned(org):
    leak = code(org, "MEC-FUI")
    leak = failures.save_failure_code(
        leak, synonyms=[" Dégagement d'huile ", "dégagement d'huile", "", "Perte d'huile"]
    )
    assert leak.synonyms == ["Dégagement d'huile", "Perte d'huile"]


@pytest.fixture
def to_classify(org, make_wo, manager_user, move):
    order = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED)
    order, _cleared = closure.save_closure(
        order,
        user=manager_user,
        expected_version=order.version,
        failure_class=code(org, "MEC"),
        failure_to_classify=True,
        failure_observed="Dégagement d'huile au vérin",
    )
    from apps.work.models import WorkOrder

    WorkOrder.objects.filter(pk=order.pk).update(base_state=S.CLOSED)
    order.refresh_from_db()
    return order


def chain(org):
    leak = code(org, "MEC-FUI")
    cause = leak.children.order_by("code").first()
    return leak, cause, cause.children.order_by("code").first()


def test_the_queue_lists_failures_to_classify(to_classify, planner_user):
    from apps.work.services import failure_triage

    assert list(failure_triage.to_classify(planner_user)) == [to_classify]


def test_classifying_a_closed_order_only_sets_the_codes(to_classify, planner_user, org):
    from apps.work.services import failure_triage

    leak, cause, remedy = chain(org)
    version, state = to_classify.version, to_classify.base_state
    order = failure_triage.classify(
        to_classify, user=planner_user, problem=leak, cause=cause, remedy=remedy, add_synonym=True
    )
    assert (order.failure_problem, order.failure_cause, order.failure_remedy) == (
        leak,
        cause,
        remedy,
    )
    assert not order.failure_to_classify
    assert order.failure_observed == "Dégagement d'huile au vérin"
    assert (order.version, order.base_state) == (version, state)
    leak.refresh_from_db()
    assert "Dégagement d'huile au vérin" in leak.synonyms


def test_an_inconsistent_chain_is_refused(to_classify, planner_user, org):
    from apps.work.services import failure_triage

    leak, cause, _remedy = chain(org)
    other_remedy = code(org, "MEC-VIB").children.first().children.first()
    with pytest.raises(ValidationError):
        failure_triage.classify(
            to_classify,
            user=planner_user,
            problem=leak,
            cause=cause,
            remedy=other_remedy,
            add_synonym=False,
        )


def test_classification_api(api_client, to_classify, planner_user, technician_user, org):
    leak, cause, remedy = chain(org)
    api_client.force_authenticate(technician_user)
    assert api_client.get("/api/v1/failures/to-classify/").status_code == 403
    api_client.force_authenticate(planner_user)
    listed = api_client.get("/api/v1/failures/to-classify/").json()
    assert [row["code"] for row in listed["results"]] == [to_classify.code]
    assert listed["results"][0]["failure_observed"] == "Dégagement d'huile au vérin"
    response = api_client.post(
        f"/api/v1/work-orders/{to_classify.pk}/classify-failure/",
        {
            "failure_problem": str(leak.pk),
            "failure_cause": str(cause.pk),
            "failure_remedy": str(remedy.pk),
            "add_synonym": True,
        },
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["failure_to_classify"] is False


def test_the_tree_carries_synonyms(api_client, planner_user, org):
    failures.save_failure_code(code(org, "MEC-FUI"), synonyms=["Dégagement d'huile"])
    api_client.force_authenticate(planner_user)
    tree = api_client.get("/api/v1/failure-codes/tree/").json()
    mec = next(row for row in tree if row["code"] == "MEC")
    leak = next(row for row in mec["children"] if row["code"] == "MEC-FUI")
    assert leak["synonyms"] == ["Dégagement d'huile"]
