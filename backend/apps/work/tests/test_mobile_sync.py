"""Synchronisation de l'application terrain (lot 26.1, E81) : idempotence, ordre, heure de saisie,
conflits et refus."""

import base64
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.models import UnitOfMeasure
from apps.inventory.models import StockoutEvent, Warehouse
from apps.inventory.services import categories, items, stock, warehouses
from apps.work.models import (
    BaseState,
    LotoStep,
    SyncOperation,
    TimeEntry,
    WorkOrderPart,
    WorkOrderTask,
    WorkRequest,
)
from apps.work.services import closure, labor, mobile_sync, resources, safety, tasks

pytestmark = pytest.mark.django_db
S = BaseState
D = Decimal
PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
    b"\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa75\x81\x84"
    b"\x00\x00\x00\x00IEND\xaeB`\x82"
)


def ago(**delta):
    return (timezone.now() - timedelta(**delta)).replace(microsecond=0)


def op(kind, at=None, key=None, **payload):
    return {
        "key": key or uuid.uuid4(),
        "kind": kind,
        "at": at or timezone.now(),
        "payload": {
            name: str(value) if isinstance(value, uuid.UUID | D) else value
            for name, value in payload.items()
        },
    }


def statuses(results):
    return [result["status"] for result in results]


@pytest.fixture
def approved(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED)


@pytest.fixture
def started(approved, manager_user, move):
    return move(approved, manager_user, S.IN_PROGRESS)


@pytest.fixture
def task(started, manager_user):
    return tasks.add_task(started, user=manager_user, description="Contrôler le niveau d'huile")


def test_a_batch_replayed_has_no_second_effect(approved, technician_user, manager_user, mec_rates):
    task = tasks.add_task(approved, user=manager_user, description="Contrôler le niveau")
    wo = approved.pk
    batch = [
        op("work_order.start", at=ago(hours=3), work_order=wo),
        op("timer.start", at=ago(hours=3), work_order=wo),
        op("timer.stop", at=ago(hours=1), work_order=wo),
        op(
            "task.result",
            at=ago(hours=1),
            work_order=wo,
            task=task.pk,
            result="OK",
            measured_value=None,
            comment="",
            original={"result": "", "measured_value": None, "comment": ""},
        ),
    ]
    first = mobile_sync.apply_batch(technician_user, batch)
    again = mobile_sync.apply_batch(technician_user, batch)
    assert statuses(first) == ["APPLIED"] * 4
    assert again == first
    assert TimeEntry.objects.filter(work_order=approved).count() == 1
    assert SyncOperation.objects.count() == 4


def test_another_users_key_is_a_new_operation(
    started, technician_user, make_member, other_site, task
):
    key = uuid.uuid4()
    batch = [op("timer.start", key=key, work_order=started.pk)]
    assert statuses(mobile_sync.apply_batch(technician_user, batch)) == ["APPLIED"]
    stranger = make_member("technician", other_site)
    [result] = mobile_sync.apply_batch(stranger, batch)
    assert (result["status"], result["code"]) == ("REJECTED", "not_found")
    assert SyncOperation.objects.filter(key=key).count() == 2


def test_a_rejected_operation_holds_the_rest_of_its_work_order_only(
    started, task, make_wo, manager_user, move, technician, technician_user
):
    labor.start_timer(started, user=technician_user)
    other = move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)
    other_task = tasks.add_task(other, user=manager_user, description="Graisser")
    results = mobile_sync.apply_batch(
        technician_user,
        [
            op("work_order.complete", work_order=started.pk),
            op(
                "task.result",
                work_order=started.pk,
                task=task.pk,
                result="OK",
                original={"result": "", "measured_value": None, "comment": ""},
            ),
            op(
                "task.result",
                work_order=other.pk,
                task=other_task.pk,
                result="NOK",
                comment="Graisseur bouché",
                original={"result": "", "measured_value": None, "comment": ""},
            ),
        ],
    )
    assert statuses(results) == ["REJECTED", "HELD", "APPLIED"]
    assert results[0]["code"] == "conditions_missing"
    assert WorkOrderTask.objects.get(pk=task.pk).result == ""
    assert SyncOperation.objects.count() == 2


def test_offline_timer_hours_are_the_entry_duration(started, technician_user, mec_rates):
    t0 = ago(hours=5)
    mobile_sync.apply_batch(
        technician_user,
        [
            op("timer.start", at=t0, work_order=started.pk),
            op("timer.stop", at=t0 + timedelta(hours=1, minutes=45), work_order=started.pk),
        ],
    )
    entry = TimeEntry.objects.get(work_order=started)
    assert (entry.started_at, entry.hours) == (t0, D("1.75"))


def test_entries_older_than_seven_days_are_rejected(started, technician_user):
    [result] = mobile_sync.apply_batch(
        technician_user, [op("timer.start", at=ago(days=8), work_order=started.pk)]
    )
    assert (result["status"], result["code"]) == ("REJECTED", "too_old")
    assert not TimeEntry.objects.exists()


def test_future_entry_time_is_brought_back_to_now(started, technician_user):
    mobile_sync.apply_batch(
        technician_user,
        [op("timer.start", at=timezone.now() + timedelta(hours=2), work_order=started.pk)],
    )
    entry = TimeEntry.objects.get(work_order=started)
    assert entry.started_at <= timezone.now()


def test_closure_after_my_own_start_is_not_a_conflict(approved, technician_user):
    results = mobile_sync.apply_batch(
        technician_user,
        [
            op("work_order.start", work_order=approved.pk),
            op(
                "closure.save",
                work_order=approved.pk,
                fields={"completion_report": "Joint changé", "failure_observed": "Fuite"},
                original={"completion_report": "", "failure_observed": ""},
            ),
        ],
    )
    assert statuses(results) == ["APPLIED", "APPLIED"]
    approved.refresh_from_db()
    assert (approved.completion_report, approved.failure_observed) == ("Joint changé", "Fuite")


def test_closure_changed_on_the_server_is_a_field_conflict(started, technician_user, manager_user):
    closure.save_closure(
        started,
        user=manager_user,
        expected_version=started.version,
        completion_report="Fuite réparée",
    )
    change = op(
        "closure.save",
        work_order=started.pk,
        fields={"completion_report": "Joint changé"},
        original={"completion_report": ""},
    )
    [result] = mobile_sync.apply_batch(technician_user, [change])
    assert result["status"] == "CONFLICT"
    [field] = result["detail"]["fields"]
    assert (field["field"], field["mine"], field["server"]) == (
        "completion_report",
        "Joint changé",
        "Fuite réparée",
    )
    assert field["label"]
    forced = op(
        "closure.save",
        work_order=started.pk,
        fields={"completion_report": "Joint changé"},
        original={"completion_report": ""},
        force=True,
    )
    assert statuses(mobile_sync.apply_batch(technician_user, [forced])) == ["APPLIED"]
    started.refresh_from_db()
    assert started.completion_report == "Joint changé"


def test_task_result_conflict_and_same_value_is_not_a_conflict(
    task, technician_user, manager_user, make_member, site
):
    colleague = make_member("maintenance_manager")
    tasks.record_result(task, user=colleague, result="NOK", comment="Niveau bas")
    blank = {"result": "", "measured_value": None, "comment": ""}
    same = op(
        "task.result",
        work_order=task.work_order_id,
        task=task.pk,
        result="NOK",
        comment="Niveau bas",
        original=blank,
    )
    assert statuses(mobile_sync.apply_batch(technician_user, [same])) == ["APPLIED"]
    other = op(
        "task.result",
        work_order=task.work_order_id,
        task=task.pk,
        result="OK",
        comment="",
        original=blank,
    )
    [result] = mobile_sync.apply_batch(technician_user, [other])
    assert result["status"] == "CONFLICT"
    assert {field["field"] for field in result["detail"]["fields"]} >= {"result"}


@pytest.fixture
def store(site):
    return warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-SFX", name="Magasin central", is_default=True), user=None
    )


@pytest.fixture
def seal(org):
    family = categories.create_category(
        organisation=org, code="HYD", name="Hydraulique", technical_family="HYDRAULIC"
    )
    sub = categories.create_category(organisation=org, parent=family, code="JNT", name="Joints")
    return items.create_item(
        organisation=org,
        category=sub,
        stock_unit=UnitOfMeasure.objects.get(organisation=org, code="pce"),
        name="Joint de vérin 80 mm",
        reference_cost=D("12.400"),
    )


def test_short_stock_is_a_conflict_then_partial_issue(
    make_wo, manager_user, move, technician, technician_user, seal, store
):
    stock.receive(seal, store, D(2), D("15"), user=None)
    wo = make_wo(lead_employee=technician)
    part = resources.save_part(
        WorkOrderPart(work_order=wo, item=seal, quantity_planned=D(5)), user=manager_user
    )
    wo = move(wo, manager_user, S.APPROVED, S.IN_PROGRESS)
    issue = {"work_order": wo.pk, "part": part.pk, "warehouse": store.pk, "quantity": D(5)}
    [result] = mobile_sync.apply_batch(technician_user, [op("part.issue", **issue)])
    assert (result["status"], result["code"]) == ("CONFLICT", "stock_short")
    assert result["detail"] == {"available": "2.000", "requested": "5.000"}
    [result] = mobile_sync.apply_batch(
        technician_user, [op("part.issue", allow_partial=True, **issue)]
    )
    assert result["status"] == "APPLIED"
    part.refresh_from_db()
    assert part.quantity_used == 2
    assert StockoutEvent.objects.filter(work_order=wo).exists()


def test_part_added_on_site_is_created_then_issued(
    started, technician_user, seal, store, manager_user
):
    stock.receive(seal, store, D(4), D("15"), user=None)
    new_part = uuid.uuid4()
    [result] = mobile_sync.apply_batch(
        technician_user,
        [
            op(
                "part.issue",
                work_order=started.pk,
                new_part=new_part,
                item=seal.pk,
                warehouse=store.pk,
                quantity=D(1),
            )
        ],
    )
    assert result["status"] == "APPLIED"
    part = WorkOrderPart.objects.get(pk=new_part)
    assert (part.work_order, part.item, part.quantity_used) == (started, seal, 1)


def test_start_requires_lockout_and_offline_lockout_unblocks_it(
    make_wo, manager_user, move, technician, technician_user
):
    wo = move(make_wo(lead_employee=technician, requires_loto=True), manager_user, S.APPROVED)
    step = safety.save_loto_step(
        LotoStep(work_order=wo, phase="LOCK", isolation_point="Q1", energy_type="ELECTRICAL"),
        user=manager_user,
    )
    [refused] = mobile_sync.apply_batch(technician_user, [op("work_order.start", work_order=wo.pk)])
    assert (refused["status"], refused["code"]) == ("REJECTED", "conditions_missing")
    t1, t2 = ago(minutes=40), ago(minutes=35)
    results = mobile_sync.apply_batch(
        technician_user,
        [
            op("loto.complete", at=t1, work_order=wo.pk, step=step.pk),
            op("work_order.start", at=t2, work_order=wo.pk),
        ],
    )
    assert statuses(results) == ["APPLIED", "APPLIED"]
    wo.refresh_from_db()
    assert (wo.base_state, wo.actual_start) == (S.IN_PROGRESS, t2)
    assert LotoStep.objects.get(pk=step.pk).done_at == t1


def test_start_already_started_is_applied_without_effect(started, technician_user):
    [result] = mobile_sync.apply_batch(
        technician_user, [op("work_order.start", work_order=started.pk)]
    )
    assert result["status"] == "APPLIED"
    assert result["result"]["already"] is True


def test_request_created_offline_keeps_its_id_and_time(technician_user, machine):
    pk, moment = uuid.uuid4(), ago(hours=2)
    [result] = mobile_sync.apply_batch(
        technician_user,
        [
            op(
                "request.create",
                at=moment,
                id=pk,
                asset=machine.pk,
                title="Bruit anormal au démarrage",
                description="",
                urgency="URGENT",
                production_stopped=False,
            )
        ],
    )
    assert result["status"] == "APPLIED"
    request = WorkRequest.objects.get(pk=pk)
    assert (request.source, request.requested_at, request.requested_by) == (
        "MOBILE",
        moment,
        technician_user,
    )
    assert result["result"]["code"] == request.code


def test_sign_after_complete_in_same_batch(approved, technician_user):
    image = "data:image/png;base64," + base64.b64encode(PNG).decode()
    results = mobile_sync.apply_batch(
        technician_user,
        [
            op("work_order.start", at=ago(hours=2), work_order=approved.pk),
            op("work_order.complete", at=ago(hours=1), work_order=approved.pk),
            op("closure.sign", work_order=approved.pk, name="Sami Ben Ali", image=image),
        ],
    )
    assert statuses(results) == ["APPLIED"] * 3
    approved.refresh_from_db()
    assert (approved.base_state, approved.signed_by_name) == (S.COMPLETED, "Sami Ben Ali")


def test_unknown_work_order_and_missing_right_are_rejected(
    started, technician_user, make_member, site
):
    storekeeper = make_member("storekeeper", site)
    [unknown] = mobile_sync.apply_batch(
        technician_user, [op("timer.start", work_order=uuid.uuid4())]
    )
    assert (unknown["status"], unknown["code"]) == ("REJECTED", "not_found")
    [forbidden] = mobile_sync.apply_batch(storekeeper, [op("timer.start", work_order=started.pk)])
    assert (forbidden["status"], forbidden["code"]) == ("REJECTED", "forbidden")
