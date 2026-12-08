"""Heure de saisie (lot 26.1, E81) : une saisie faite hors-ligne garde l'heure du téléphone."""

import base64
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.common import clock
from apps.common.exceptions import BusinessRuleError
from apps.work.models import BaseState, LotoStep, Timesheet, WorkOrderTask
from apps.work.services import closure, labor, requests, safety, tasks, timesheets

pytestmark = pytest.mark.django_db
S = BaseState
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


def earlier(hours: float):
    return (timezone.now() - timedelta(hours=hours)).replace(microsecond=0)


def test_clock_defaults_to_now_and_restores():
    assert abs((clock.now() - timezone.now()).total_seconds()) < 2
    moment = earlier(5)
    with clock.at(moment):
        assert clock.now() == moment
        inner = earlier(1)
        with clock.at(inner):
            assert clock.now() == inner
        assert clock.now() == moment
    assert abs((clock.now() - timezone.now()).total_seconds()) < 2


def test_timer_hours_follow_the_entry_times(started, technician_user, mec_rates):
    t0 = earlier(4)
    with clock.at(t0):
        labor.start_timer(started, user=technician_user)
    with clock.at(t0 + timedelta(hours=2, minutes=30)):
        entry = labor.stop_timer(started, user=technician_user)
    assert entry.started_at == t0
    assert entry.ended_at == t0 + timedelta(hours=2, minutes=30)
    assert entry.hours == Decimal("2.50")


def test_task_result_and_loto_step_are_dated_at_entry(started, technician_user, manager_user):
    task = tasks.add_task(started, user=manager_user, description="Contrôler le niveau")
    step = safety.save_loto_step(
        LotoStep(work_order=started, phase="LOCK", isolation_point="Q1", energy_type="ELECTRICAL"),
        user=manager_user,
    )
    moment = earlier(2)
    with clock.at(moment):
        tasks.record_result(task, user=technician_user, result="OK")
        safety.complete_loto_step(step, user=technician_user)
    assert WorkOrderTask.objects.get(pk=task.pk).done_at == moment
    assert LotoStep.objects.get(pk=step.pk).done_at == moment


def test_start_and_completion_dates_follow_the_entry(make_wo, manager_user, move, technician):
    wo = move(make_wo(lead_employee=technician), manager_user, S.APPROVED)
    t1, t2 = earlier(6), earlier(3)
    with clock.at(t1):
        wo = move(wo, manager_user, S.IN_PROGRESS)
    with clock.at(t2):
        wo = move(wo, manager_user, S.COMPLETED)
    wo.refresh_from_db()
    assert (wo.actual_start, wo.actual_end) == (t1, t2)


def test_request_and_signature_are_dated_at_entry(
    started, machine, requester, technician_user, move, manager_user
):
    moment = earlier(1)
    with clock.at(moment):
        request = requests.create_request(user=requester, asset=machine, title="Bruit anormal")
    assert request.requested_at == moment
    wo = move(started, manager_user, S.COMPLETED)
    with clock.at(moment):
        wo = closure.sign(wo, user=technician_user, name="Sami", image=PNG)
    assert wo.signed_at == moment
    assert base64.b64encode(PNG)  # image valide


def test_locked_week_checks_the_entry_time(started, technician_user, technician):
    last_week = timezone.now() - timedelta(days=7)
    week_start = timesheets.week_of_moment(technician, last_week)
    Timesheet.objects.create(employee=technician, week_start=week_start, status="SUBMITTED")
    with clock.at(last_week), pytest.raises(BusinessRuleError) as error:
        labor.start_timer(started, user=technician_user)
    assert error.value.code == "week_locked"
