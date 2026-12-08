from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.core.models import CostCenter, UnitOfMeasure
from apps.inventory.models import Reservation, StockoutEvent, Warehouse
from apps.inventory.services import categories, items, stock, warehouses
from apps.work.models import BaseState, WorkOrder, WorkOrderPart
from apps.work.services import parts_stock, resources

pytestmark = pytest.mark.django_db
S = BaseState
D = Decimal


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


@pytest.fixture
def stocked(seal, store):
    stock.receive(seal, store, D(10), D("15"), user=None)
    return stock.line_for(seal, store)


def add_part(work_order, item, planned, user):
    return resources.save_part(
        WorkOrderPart(work_order=work_order, item=item, quantity_planned=D(planned)), user=user
    )


def test_rule_08_issue_on_a_work_order(make_wo, manager_user, machine, seal, store, stocked):
    work_order = make_wo()
    part = add_part(work_order, seal, 2, manager_user)
    result = parts_stock.issue_part(part, user=manager_user, quantity=D(2))
    assert result.served == 2
    [movement] = result.movements
    assert (movement.work_order, movement.asset, movement.work_order_part) == (
        work_order,
        machine,
        part,
    )
    part.refresh_from_db()
    assert (part.quantity_used, part.unit_cost, part.cost) == (2, D("15.000"), D("30.000"))
    assert part.warehouse == store
    work_order.refresh_from_db()
    assert work_order.parts_cost == D("30.000")
    assert stock.line_for(seal, store).qty_on_hand == 8


def test_approval_reserves_and_cancellation_releases(
    make_wo, manager_user, seal, store, stocked, move
):
    work_order = make_wo()
    part = add_part(work_order, seal, 3, manager_user)
    move(work_order, manager_user, S.APPROVED)
    reservation = Reservation.objects.get(work_order_part=part)
    assert (reservation.status, reservation.quantity) == ("ACTIVE", 3)
    assert stock.line_for(seal, store).qty_reserved == 3
    move(work_order, manager_user, S.CANCELLED, comment="Plus nécessaire")
    reservation.refresh_from_db()
    assert reservation.status == "RELEASED"
    assert stock.line_for(seal, store).qty_reserved == 0


def test_closure_releases_what_was_not_issued(
    make_wo, manager_user, improvement, seal, store, stocked, move
):
    work_order = make_wo(wo_type=improvement)
    part = add_part(work_order, seal, 3, manager_user)
    move(work_order, manager_user, S.APPROVED, S.IN_PROGRESS)
    parts_stock.issue_part(part, user=manager_user, quantity=D(1))
    assert stock.line_for(seal, store).qty_reserved == 2
    move(WorkOrder.objects.get(pk=work_order.pk), manager_user, S.COMPLETED, S.CLOSED)
    assert stock.line_for(seal, store).qty_reserved == 0
    assert not Reservation.objects.filter(status="ACTIVE").exists()


def test_a_reservation_is_kept_for_its_work_order(make_wo, manager_user, seal, store, move):
    stock.receive(seal, store, D(3), D("15"), user=None)
    first = make_wo()
    mine = add_part(first, seal, 3, manager_user)
    move(first, manager_user, S.APPROVED)
    other = make_wo(title="Autre fuite")
    theirs = add_part(other, seal, 1, manager_user)
    refused = parts_stock.issue_part(theirs, user=manager_user, quantity=D(1))
    assert (refused.served, refused.shortfall) == (0, 1)
    assert StockoutEvent.objects.get().work_order == other
    served = parts_stock.issue_part(mine, user=manager_user, quantity=D(3))
    assert served.served == 3


def test_a_return_comes_back_at_its_issue_cost(make_wo, manager_user, seal, store, stocked):
    work_order = make_wo()
    part = add_part(work_order, seal, 2, manager_user)
    parts_stock.issue_part(part, user=manager_user, quantity=D(2))
    stock.receive(seal, store, D(10), D("30"), user=None)  # le CUMP change
    movement = parts_stock.return_part(part, user=manager_user, quantity=D(1))
    assert movement.unit_cost == D("15.0000")
    part.refresh_from_db()
    assert (part.quantity_used, part.cost) == (1, D("15.000"))
    work_order.refresh_from_db()
    assert work_order.parts_cost == D("15.000")


def test_a_return_cannot_exceed_what_was_issued(make_wo, manager_user, seal, stocked):
    part = add_part(make_wo(), seal, 2, manager_user)
    parts_stock.issue_part(part, user=manager_user, quantity=D(1))
    with pytest.raises(ValidationError) as error:
        parts_stock.return_part(part, user=manager_user, quantity=D(2))
    assert "quantity" in error.value.message_dict


def test_a_work_order_without_machine_imputes_a_cost_center(
    make_wo, manager_user, line, site, seal, stocked
):
    work_order = make_wo(location=line)
    part = add_part(work_order, seal, 1, manager_user)
    with pytest.raises(ValidationError):
        parts_stock.issue_part(part, user=manager_user, quantity=D(1))
    center = CostCenter.objects.create(site=site, code="CC-BAT", name="Bâtiments")
    result = parts_stock.issue_part(part, user=manager_user, quantity=D(1), cost_center=center)
    assert result.movements[0].cost_center == center


def test_quantity_used_of_a_stocked_part_is_read_only(
    api_client, make_wo, manager_user, org, seal, stocked
):
    work_order = make_wo()
    part = add_part(work_order, seal, 2, manager_user)
    url = f"/api/v1/work-orders/{work_order.pk}/parts/{part.pk}/"
    api_client.force_authenticate(manager_user)
    response = api_client.patch(url, {"quantity_used": "2"}, format="json")
    assert response.status_code == 400
    assert response.json()["errors"]["quantity_used"] == ["Sortez la pièce du magasin."]
    loose = items.create_item(
        organisation=org,
        category=seal.category,
        stock_unit=seal.stock_unit,
        name="Colle frein-filet",
        reference_cost=D("8.000"),
        stock_policy="NON_STOCKED",
    )
    other = add_part(work_order, loose, 1, manager_user)
    url = f"/api/v1/work-orders/{work_order.pk}/parts/{other.pk}/"
    response = api_client.patch(url, {"quantity_used": "2"}, format="json")
    assert response.status_code == 200, response.data
    assert response.json()["cost"] == "16.000"


def test_the_technician_issues_on_his_work_order_only(
    api_client, make_wo, manager_user, technician, technician_user, seal, store, stocked
):
    mine = make_wo(lead_employee=technician)
    part = add_part(mine, seal, 1, manager_user)
    api_client.force_authenticate(technician_user)
    response = api_client.post(
        f"/api/v1/work-orders/{mine.pk}/parts/{part.pk}/issue/", {"quantity": "1"}, format="json"
    )
    assert response.status_code == 200, response.data
    body = response.json()
    assert (body["served"], body["part"]["quantity_used"]) == ("1.000", "1.000")
    other = make_wo(title="Pas le sien")
    foreign = add_part(other, seal, 1, manager_user)
    response = api_client.post(
        f"/api/v1/work-orders/{other.pk}/parts/{foreign.pk}/issue/",
        {"quantity": "1"},
        format="json",
    )
    assert response.status_code == 403


# Lot 20.1 (E74) : un article sérialisé ne sort pas par « Sortir » ni ne revient par « Retourner ».


@pytest.fixture
def serial_seal(seal, store):
    items.update_item(seal, tracking="SERIAL")
    stock.receive(seal, store, D(2), D("15"), user=None, serial_numbers=["J-1", "J-2"])
    return seal


def test_issue_part_serial_refused(make_wo, manager_user, serial_seal, store):
    part = add_part(make_wo(), serial_seal, 1, manager_user)
    with pytest.raises(ValidationError) as error:
        parts_stock.issue_part(part, user=manager_user, quantity=D(1))
    assert "Remplacer un composant" in error.value.message_dict["item"][0]
    assert stock.line_for(serial_seal, store).qty_on_hand == 2


def test_return_part_serial_refused(make_wo, manager_user, serial_seal):
    part = add_part(make_wo(), serial_seal, 1, manager_user)
    with pytest.raises(ValidationError) as error:
        parts_stock.return_part(part, user=manager_user, quantity=D(1))
    assert "Déposez" in error.value.message_dict["quantity"][0]
