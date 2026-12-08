"""Bloc 3.3 (E59) : centre de coût de la machine, repris par ses OT pour l'imputation."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets as asset_services
from apps.core.models import CostCenter
from apps.inventory.services import stock
from apps.work.models import WorkOrderPart
from apps.work.services import parts_stock, resources

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def production(site):
    return CostCenter.objects.create(site=site, code="CC-PROD", name="Production")


@pytest.fixture
def elsewhere(other_site):
    return CostCenter.objects.create(site=other_site, code="CC-PROD", name="Production")


@pytest.fixture
def costed(machine, production):
    return asset_services.update_asset(
        machine, expected_version=machine.version, cost_center=production
    )


@pytest.fixture
def stocked(motor, store):
    stock.receive(motor, store, D(5), D("100"), user=None)
    return stock.line_for(motor, store)


def _part(work_order, item, user):
    return resources.save_part(
        WorkOrderPart(work_order=work_order, item=item, quantity_planned=D(1)), user=user
    )


def test_a_machine_takes_a_cost_center_of_its_site(costed, production, elsewhere, component):
    assert costed.cost_center == production
    with pytest.raises(ValidationError) as error:
        asset_services.update_asset(costed, expected_version=costed.version, cost_center=elsewhere)
    assert error.value.message_dict["cost_center"] == [
        "Le centre de coût doit être sur le site de la machine."
    ]
    with pytest.raises(ValidationError) as error:
        asset_services.update_asset(
            component, expected_version=component.version, cost_center=production
        )
    assert error.value.message_dict["cost_center"] == [
        "Le centre de coût se choisit sur la machine."
    ]


def test_a_work_order_copies_the_machine_cost_center(make_wo, costed, component, production):
    work_order = make_wo(asset=component)
    assert work_order.cost_center == production
    asset_services.update_asset(costed, expected_version=costed.version, cost_center=None)
    work_order.refresh_from_db()
    assert work_order.cost_center == production


def test_a_part_issue_is_imputed_to_the_work_order_cost_center(
    make_wo, costed, production, site, manager_user, motor, stocked
):
    work_order = make_wo()
    part = _part(work_order, motor, manager_user)
    [movement] = parts_stock.issue_part(part, user=manager_user, quantity=D(1)).movements
    assert (movement.cost_center, movement.work_order, movement.asset) == (
        production,
        work_order,
        costed,
    )
    other = CostCenter.objects.create(site=site, code="CC-MAINT", name="Maintenance")
    [movement] = parts_stock.issue_part(
        part, user=manager_user, quantity=D(1), cost_center=other
    ).movements
    assert movement.cost_center == other


def test_an_order_without_cost_center_keeps_rule_7(make_wo, machine, manager_user, motor, stocked):
    work_order = make_wo()
    assert work_order.cost_center is None
    part = _part(work_order, motor, manager_user)
    [movement] = parts_stock.issue_part(part, user=manager_user, quantity=D(1)).movements
    assert (movement.cost_center, movement.work_order, movement.asset) == (
        None,
        work_order,
        machine,
    )


def test_the_asset_api_reads_and_writes_the_cost_center(
    api_client, manager_user, machine, production, elsewhere, make_wo
):
    api_client.force_authenticate(manager_user)
    url = f"/api/v1/assets/{machine.id}/"
    body = {"cost_center": str(elsewhere.id), "version": machine.version}
    assert api_client.patch(url, body, format="json").status_code == 400
    body["cost_center"] = str(production.id)
    response = api_client.patch(url, body, format="json")
    assert response.status_code == 200, response.json()
    assert (response.json()["cost_center_code"], response.json()["cost_center_name"]) == (
        "CC-PROD",
        "Production",
    )
    work_order = make_wo()
    detail = api_client.get(f"/api/v1/work-orders/{work_order.id}/").json()
    assert (detail["cost_center"], detail["cost_center_code"]) == (str(production.id), "CC-PROD")
