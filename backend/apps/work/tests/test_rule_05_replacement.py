"""Remplacement d'un composant non sérialisé via un OT (lot 12.1, règle 5)."""

from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.assets.models import Asset, MountingHistory
from apps.assets.services import assets
from apps.inventory.models import StockMovement
from apps.inventory.services import stock
from apps.work.models import BaseState, WorkOrderPart
from apps.work.services import components, resources

pytestmark = pytest.mark.django_db
S = BaseState
D = Decimal


def test_rule_05_replacement_removes_mounts_and_issues_in_one_go(
    running, manager_user, fitted, motor, store, in_stock, breakage, machine
):
    mounted = components.replace_component(
        running,
        user=manager_user,
        component=fitted,
        removal_reason=breakage,
        removal_comment="Bobinage grillé",
    )
    removed = mounted.replaces
    assert removed.removed_at is not None
    assert (removed.removal_reason, removed.removal_comment, removed.removal_work_order) == (
        breakage,
        "Bobinage grillé",
        running,
    )
    assert mounted.removed_at is None
    assert (mounted.mount_work_order, mounted.item, mounted.machine, mounted.quantity) == (
        running,
        motor,
        machine,
        D(1),
    )
    assert stock.line_for(motor, store).qty_available == 2
    part = WorkOrderPart.objects.get(work_order=running, item=motor)
    assert mounted.work_order_part == part
    assert (part.quantity_used, part.cost) == (D(1), D("100.000"))
    fitted.refresh_from_db()
    assert fitted.installed_on == timezone.localdate()


def test_rule_05_shortage_writes_nothing(running, manager_user, fitted, motor, store, breakage):
    with pytest.raises(ValidationError) as error:
        components.replace_component(
            running, user=manager_user, component=fitted, removal_reason=breakage
        )
    assert "quantity" in error.value.message_dict
    assert MountingHistory.objects.count() == 0
    assert WorkOrderPart.objects.filter(work_order=running).count() == 0
    assert StockMovement.objects.filter(item_stock__item=motor).count() == 0
    fitted.refresh_from_db()
    assert fitted.installed_on == date(2024, 3, 1)


def test_rule_05_reuses_the_planned_part_and_its_reservation(
    make_wo, manager_user, move, fitted, motor, store, in_stock, breakage
):
    work_order = make_wo()
    part = resources.save_part(
        WorkOrderPart(work_order=work_order, item=motor, quantity_planned=D(1)), user=manager_user
    )
    work_order = move(work_order, manager_user, S.APPROVED, S.IN_PROGRESS)
    assert stock.line_for(motor, store).qty_reserved == 1
    mounted = components.replace_component(
        work_order, user=manager_user, component=fitted, removal_reason=breakage
    )
    assert mounted.work_order_part == part
    assert WorkOrderPart.objects.filter(work_order=work_order).count() == 1
    line = stock.line_for(motor, store)
    assert (line.qty_reserved, line.qty_on_hand) == (0, 2)


def test_first_replacement_records_the_original_mounting(
    running, manager_user, fitted, motor, in_stock, breakage, component
):
    mounted = components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage
    )
    removed = mounted.replaces
    assert removed.item == motor
    assert timezone.localtime(removed.mounted_at).date() == date(2024, 3, 1)


def test_first_replacement_without_mounting_date(running, manager_user, fitted, in_stock, breakage):
    Asset.objects.filter(pk=fitted.pk).update(installed_on=None)
    fitted.refresh_from_db()
    mounted = components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage
    )
    assert mounted.replaces.mounted_at is None


def test_two_replacements_chain_the_history(
    running, manager_user, fitted, in_stock, breakage, wear
):
    first = components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage
    )
    second = components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=wear
    )
    rows = MountingHistory.objects.filter(asset=fitted)
    assert rows.count() == 3
    assert rows.filter(removed_at__isnull=True).get() == second
    first.refresh_from_db()
    assert second.replaces == first
    assert first.removal_reason == wear and first.removed_at is not None


def test_equivalent_item_is_recorded_without_changing_the_spare_item(
    running, manager_user, fitted, motor, make_item, store, breakage
):
    other = make_item("Moteur 7,5 kW (équivalent)")
    stock.receive(other, store, D(2), D("80"), user=None)
    mounted = components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage, item=other
    )
    assert mounted.item == other
    fitted.refresh_from_db()
    assert fitted.spare_item == motor


def test_non_stocked_item_is_declared_on_the_work_order(
    running, manager_user, fitted, make_item, breakage
):
    special = make_item("Moteur spécial", stock_policy="NON_STOCKED")
    mounted = components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage, item=special
    )
    part = mounted.work_order_part
    assert (part.item, part.quantity_used, part.cost) == (special, D(1), D("90.000"))
    assert StockMovement.objects.filter(item_stock__item=special).count() == 0


def test_only_in_progress_work_orders(make_wo, manager_user, move, fitted, in_stock, breakage):
    approved = move(make_wo(), manager_user, S.APPROVED)
    finished = move(make_wo(), manager_user, S.APPROVED, S.IN_PROGRESS, S.COMPLETED)
    for work_order in (approved, finished):
        with pytest.raises(ValidationError):
            components.replace_component(
                work_order, user=manager_user, component=fitted, removal_reason=breakage
            )
    assert MountingHistory.objects.count() == 0


def test_component_must_belong_to_the_work_order_machine(
    running, manager_user, fitted, in_stock, breakage, site, machine, other_machine, motor_type
):
    elsewhere = assets.create_asset(
        site=other_machine.site,
        node_type="COMPONENT",
        parent=other_machine,
        asset_class=motor_type,
        code="X-M1",
        name="Moteur",
    )
    group = assets.create_asset(
        site=site, node_type="SUB_ASSEMBLY", parent=machine, code="PR-400-H", name="Hydraulique"
    )
    retired = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor_type,
        code="PR-400-M2",
        name="Moteur secondaire",
    )
    Asset.objects.filter(pk=retired.pk).update(status="DECOMMISSIONED")
    retired.refresh_from_db()
    for node in (elsewhere, group, machine, retired):
        with pytest.raises(ValidationError):
            components.replace_component(
                running, user=manager_user, component=node, removal_reason=breakage
            )
    assert MountingHistory.objects.count() == 0


def test_replaceable_components_lists_the_tree(
    make_wo, running, fitted, site, machine, motor_type, manager_user, line
):
    second = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor_type,
        code="PR-400-M2",
        name="Moteur secondaire",
    )
    assert components.replaceable_components(running) == [fitted, second]
    on_component = make_wo(asset=second)
    assert components.replaceable_components(on_component) == [second]
    without_machine = make_wo(location=line)
    assert components.replaceable_components(without_machine) == []
