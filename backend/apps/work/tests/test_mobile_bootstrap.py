"""Instantané de l'application terrain (lot 26.1, E81) : mes OT, machines, stock, codes."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.models import UnitOfMeasure
from apps.inventory.models import Warehouse
from apps.inventory.services import categories, items, stock, warehouses
from apps.work.models import BaseState, LotoStep, WorkOrderAssignment, WorkOrderPart
from apps.work.services import labor, mobile_bootstrap, resources, safety, tasks

pytestmark = pytest.mark.django_db
S = BaseState
D = Decimal


@pytest.fixture
def store(site):
    return warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-SFX", name="Magasin central", is_default=True), user=None
    )


@pytest.fixture
def far_store(other_site):
    return warehouses.save_warehouse(
        Warehouse(site=other_site, code="MAG-SOU", name="Magasin Sousse", is_default=True),
        user=None,
    )


@pytest.fixture
def family(org):
    family = categories.create_category(
        organisation=org, code="HYD", name="Hydraulique", technical_family="HYDRAULIC"
    )
    return categories.create_category(organisation=org, parent=family, code="JNT", name="Joints")


def make_item(org, family, name):
    return items.create_item(
        organisation=org,
        category=family,
        stock_unit=UnitOfMeasure.objects.get(organisation=org, code="pce"),
        name=name,
        reference_cost=D("12.400"),
    )


def codes(snapshot):
    return {row["code"] for row in snapshot["work_orders"]}


def test_snapshot_lists_my_open_work_orders_only(
    make_wo, manager_user, move, technician, technician_user, trades, leader, mec_rates
):
    soon = timezone.now() + timedelta(hours=1)
    mine = move(make_wo(lead_employee=technician, planned_start=soon), manager_user, S.APPROVED)
    assigned = move(make_wo(), manager_user, S.APPROVED)
    labor.save_assignment(
        WorkOrderAssignment(
            work_order=assigned, trade=trades["MEC"], employee=technician, planned_hours=D(2)
        ),
        user=manager_user,
    )
    later = timezone.now() + timedelta(days=10)
    move(make_wo(lead_employee=technician, planned_start=later), manager_user, S.APPROVED)
    cancelled = move(make_wo(lead_employee=technician), manager_user, S.APPROVED)
    move(cancelled, manager_user, S.CANCELLED, comment="Plus utile")
    move(make_wo(lead_employee=leader), manager_user, S.APPROVED)
    running = move(make_wo(lead_employee=leader), manager_user, S.APPROVED, S.IN_PROGRESS)
    labor.start_timer(running, user=technician_user, employee=technician)
    snapshot = mobile_bootstrap.snapshot(technician_user)
    assert codes(snapshot) == {mine.code, assigned.code, running.code}
    [row] = [row for row in snapshot["work_orders"] if row["code"] == running.code]
    assert row["my_timer_started_at"] is not None
    assert snapshot["profile"]["employee_id"] == technician.pk


def test_snapshot_work_order_carries_tasks_parts_lockout_and_closure(
    make_wo, manager_user, move, technician, technician_user, org, family, store
):
    seal = make_item(org, family, "Joint de vérin 80 mm")
    stock.receive(seal, store, D(10), D("15"), user=None)
    wo = make_wo(lead_employee=technician, requires_loto=True)
    resources.save_part(
        WorkOrderPart(work_order=wo, item=seal, quantity_planned=D(2)), user=manager_user
    )
    tasks.add_task(wo, user=manager_user, description="Contrôler le niveau d'huile")
    safety.save_loto_step(
        LotoStep(work_order=wo, phase="LOCK", isolation_point="Q1", energy_type="ELECTRICAL"),
        user=manager_user,
    )
    move(wo, manager_user, S.APPROVED)
    [row] = mobile_bootstrap.snapshot(technician_user)["work_orders"]
    assert row["base_state"] == S.APPROVED
    assert (row["can_execute"], row["can_start"], row["can_complete"]) == (True, True, True)
    assert row["requires_loto"] is True
    assert [step["isolation_point"] for step in row["loto_steps"]] == ["Q1"]
    assert [task["description"] for task in row["tasks"]] == ["Contrôler le niveau d'huile"]
    [part] = row["parts"]
    assert (part["item_code"], part["quantity_planned"], part["available"]) == (
        seal.code,
        D(2),
        D(10),
    )
    assert part["stocked"] is True
    assert row["closure"]["completion_report"] == ""
    assert row["asset"]["code"]


def test_snapshot_has_no_amount(make_wo, manager_user, move, technician, technician_user):
    move(make_wo(lead_employee=technician), manager_user, S.APPROVED)
    snapshot = mobile_bootstrap.snapshot(technician_user)

    def keys(value):
        if isinstance(value, dict):
            for key, inner in value.items():
                yield key
                yield from keys(inner)
        elif isinstance(value, list):
            for inner in value:
                yield from keys(inner)

    forbidden = ("cost", "rate", "price", "amount", "salary")
    assert not [key for key in keys(snapshot) if any(word in key.split("_") for word in forbidden)]


def test_snapshot_machines_and_items_are_limited_to_my_sites(
    technician_user, machine, other_machine, org, family, store, far_store
):
    here = make_item(org, family, "Joint ici")
    there = make_item(org, family, "Joint là-bas")
    stock.receive(here, store, D(3), D("15"), user=None)
    stock.receive(there, far_store, D(3), D("15"), user=None)
    snapshot = mobile_bootstrap.snapshot(technician_user)
    machines = {row["id"] for row in snapshot["machines"]}
    assert machine.pk in machines and other_machine.pk not in machines
    item_ids = {row["id"] for row in snapshot["items"]}
    assert here.pk in item_ids and there.pk not in item_ids
    [line] = [row for row in snapshot["items"] if row["id"] == here.pk][0]["warehouses"]
    assert (line["code"], line["available"]) == ("MAG-SFX", D(3))
    assert snapshot["failure_codes"]
    assert snapshot["profile"]["site_ids"]


def test_snapshot_query_count_is_bounded(
    make_wo, manager_user, move, technician, technician_user, django_assert_max_num_queries
):
    for number in range(10):
        wo = make_wo(lead_employee=technician, title=f"Contrôle {number}")
        tasks.add_task(wo, user=manager_user, description="Vérifier")
        move(wo, manager_user, S.APPROVED)
    with django_assert_max_num_queries(40):
        snapshot = mobile_bootstrap.snapshot(technician_user)
    assert len(snapshot["work_orders"]) == 10


def test_snapshot_items_need_the_stock_right(make_custom_member, site, org, family, store):
    seal = make_item(org, family, "Joint ici")
    stock.receive(seal, store, D(3), D("15"), user=None)
    reader = make_custom_member("work.view_workorder", site=site)
    assert mobile_bootstrap.snapshot(reader)["items"] == []
    stocker = make_custom_member("work.view_workorder", "inventory.view_itemstock", site=site)
    assert [row["id"] for row in mobile_bootstrap.snapshot(stocker)["items"]] == [seal.pk]
