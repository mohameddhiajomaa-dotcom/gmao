from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.work.models import BaseState, WorkOrder
from apps.work.services import tasks

pytestmark = pytest.mark.django_db
S = BaseState


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


def url(wo, suffix=""):
    return f"/api/v1/work-orders/{wo.id}/tasks/{suffix}"


def test_tasks_are_numbered_and_reordered(started, manager_user):
    first = tasks.add_task(started, user=manager_user, description="Consigner la presse")
    second = tasks.add_task(started, user=manager_user, description="Remplacer le joint")
    third = tasks.add_task(started, user=manager_user, description="Essai à vide")
    assert [t.sequence for t in (first, second, third)] == [1, 2, 3]
    tasks.reorder_tasks(started, [third.pk, first.pk, second.pk], user=manager_user)
    assert list(started.tasks.order_by("sequence").values_list("description", flat=True)) == [
        "Essai à vide",
        "Consigner la presse",
        "Remplacer le joint",
    ]


def test_a_measure_outside_its_range_is_nok(started, manager_user):
    task = tasks.add_task(
        started,
        user=manager_user,
        description="Pression du circuit",
        result_type="MEASURE",
        expected_min=Decimal("180"),
        expected_max=Decimal("220"),
    )
    tasks.record_result(task, user=manager_user, measured_value=Decimal("235"))
    task.refresh_from_db()
    assert (task.result, task.done_by) == ("NOK", manager_user)
    tasks.record_result(task, user=manager_user, measured_value=Decimal("200"))
    task.refresh_from_db()
    assert task.result == "OK"


def test_a_measure_needs_a_value_and_an_observation_needs_a_comment(started, manager_user):
    measure = tasks.add_task(started, user=manager_user, description="T°", result_type="MEASURE")
    with pytest.raises(ValidationError) as error:
        tasks.record_result(measure, user=manager_user)
    assert "measured_value" in error.value.message_dict
    note = tasks.add_task(started, user=manager_user, description="État", result_type="TEXT")
    with pytest.raises(ValidationError) as error:
        tasks.record_result(note, user=manager_user, comment=" ")
    assert "comment" in error.value.message_dict


def test_an_inverted_range_is_refused(started, manager_user):
    with pytest.raises(ValidationError) as error:
        tasks.add_task(
            started,
            user=manager_user,
            description="Pression",
            result_type="MEASURE",
            expected_min=Decimal("5"),
            expected_max=Decimal("1"),
        )
    assert "expected_max" in error.value.message_dict


def test_results_only_while_in_progress(make_wo, manager_user, move):
    wo = move(make_wo(), manager_user, S.APPROVED)
    task = tasks.add_task(wo, user=manager_user, description="Contrôle")
    with pytest.raises(BusinessRuleError) as error:
        tasks.record_result(task, user=manager_user, result="OK")
    assert error.value.code == "not_in_progress"


def test_a_task_with_a_result_is_not_deleted(started, manager_user):
    task = tasks.add_task(started, user=manager_user, description="Contrôle")
    tasks.record_result(task, user=manager_user, result="OK")
    with pytest.raises(BusinessRuleError) as error:
        tasks.delete_task(task, user=manager_user)
    assert error.value.code == "has_result"
    tasks.clear_result(task, user=manager_user)
    tasks.delete_task(task, user=manager_user)
    assert not started.tasks.exists()


def test_a_closed_work_order_has_a_read_only_checklist(started, manager_user, move, improvement):
    # Amélioratif : la règle 1 (correctifs, lot 6.2) n'interfère pas avec ce test.
    WorkOrder.objects.filter(pk=started.pk).update(wo_type=improvement)
    closed = move(started, manager_user, S.COMPLETED, S.CLOSED)
    with pytest.raises(BusinessRuleError) as error:
        tasks.add_task(closed, user=manager_user, description="Après coup")
    assert error.value.code == "locked"


def test_only_an_executor_records_results_through_the_api(
    api_client, started, manager_user, technician_user, other_technician_user
):
    task = tasks.add_task(started, user=manager_user, description="Contrôle visuel")
    api_client.force_authenticate(other_technician_user)
    assert api_client.patch(url(started, f"{task.id}/"), {"result": "OK"}).status_code == 403
    api_client.force_authenticate(technician_user)
    response = api_client.patch(url(started, f"{task.id}/"), {"result": "NOK", "comment": "Fuite"})
    assert response.status_code == 200, response.json()
    assert (response.json()["result"], response.json()["done_by_name"]) == (
        "NOK",
        technician_user.full_name,
    )
    wo = api_client.get(f"/api/v1/work-orders/{started.id}/").json()
    assert (wo["tasks_done"], wo["tasks_total"]) == (1, 1)


def test_the_executor_adds_a_task_and_lists_the_checklist(api_client, started, technician_user):
    api_client.force_authenticate(technician_user)
    response = api_client.post(
        url(started),
        {"description": "Mesurer la pression", "result_type": "MEASURE", "expected_max": "220"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    rows = api_client.get(url(started)).json()
    assert [row["sequence"] for row in rows] == [1]
    assert rows[0]["result"] in ("", None)


def test_a_storekeeper_does_not_edit_the_checklist(api_client, started, make_member, site):
    api_client.force_authenticate(make_member("storekeeper", site))
    assert api_client.get(url(started)).status_code == 200
    assert api_client.post(url(started), {"description": "x"}, format="json").status_code == 403
