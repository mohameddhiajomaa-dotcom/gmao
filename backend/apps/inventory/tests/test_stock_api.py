from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.tests.factories import SiteFactory
from apps.inventory.models import Warehouse
from apps.inventory.services import stock, warehouses

pytestmark = pytest.mark.django_db
URL = "/api/v1/"


def post(api_client, user, path, body):
    api_client.force_authenticate(user)
    return api_client.post(URL + path, body, format="json")


@pytest.fixture
def storekeeper(make_member, site):
    return make_member("storekeeper", site)


@pytest.fixture
def stocked(bearing, store):
    stock.receive(bearing, store, Decimal(20), Decimal("6"), user=None)
    return stock.line_for(bearing, store)


@pytest.fixture
def technician(make_member, site, work_order):
    from apps.people.models import JobTitle
    from apps.people.services import employees
    from apps.people.services import organisation as organisation_services

    user = make_member("technician", site)
    title = organisation_services.save_job_title(
        JobTitle(
            organisation=site.organisation,
            code="TECH",
            name="Technicien",
            default_category="TECHNICIAN",
        )
    )
    employee = employees.create_employee(
        employee_number="M0001", first_name="Amine", last_name="Mansour", site=site, job_title=title
    )
    employees.link_user(employee, user)
    type(work_order).objects.filter(pk=work_order.pk).update(lead_employee=employee)
    return user


def test_storekeeper_receives(api_client, storekeeper, bearing, store):
    response = post(
        api_client,
        storekeeper,
        "stock-movements/receive/",
        {"item": str(bearing.pk), "warehouse": str(store.pk), "quantity": "10", "unit_cost": "5"},
    )
    assert response.status_code == 201, response.data
    assert response.json()["movement_type"] == "RECEIPT"
    assert stock.line_for(bearing, store).qty_on_hand == 10


def test_technician_cannot_receive(api_client, technician, bearing, store):
    response = post(
        api_client,
        technician,
        "stock-movements/receive/",
        {"item": str(bearing.pk), "warehouse": str(store.pk), "quantity": "10", "unit_cost": "5"},
    )
    assert response.status_code == 403


def test_technician_issues_on_his_work_order_only(
    api_client, technician, bearing, store, stocked, work_order, cost_center
):
    body = {"item": str(bearing.pk), "warehouse": str(store.pk), "quantity": "3"}
    response = post(
        api_client, technician, "stock-movements/issue/", {**body, "work_order": str(work_order.pk)}
    )
    assert response.status_code == 200, response.data
    assert (response.json()["served"], response.json()["shortfall"]) == ("3.000", "0.000")
    assert response.json()["movements"][0]["asset"] == str(work_order.asset_id)
    response = post(
        api_client,
        technician,
        "stock-movements/issue/",
        {**body, "cost_center": str(cost_center.pk)},
    )
    assert response.status_code == 403


def test_issue_without_imputation_refused(api_client, storekeeper, bearing, store, stocked):
    response = post(
        api_client,
        storekeeper,
        "stock-movements/issue/",
        {"item": str(bearing.pk), "warehouse": str(store.pk), "quantity": "3"},
    )
    assert response.status_code == 400
    assert "imputation" in response.json()["errors"]


def test_stock_list_is_scoped_and_filtered(
    api_client, org, storekeeper, bearing, store, stocked, grease
):
    elsewhere = warehouses.save_warehouse(
        Warehouse(site=SiteFactory(organisation=org, code="SOU"), code="MAG-SOU", name="Sousse"),
        user=None,
    )
    stock.receive(bearing, elsewhere, Decimal(5), Decimal("6"), user=None)
    stock.line_for(grease, store)  # ligne vide
    api_client.force_authenticate(storekeeper)
    rows = api_client.get(URL + "stock/").json()["results"]
    assert {row["warehouse_code"] for row in rows} == {"MAG-SFX"}
    in_stock = api_client.get(URL + "stock/", {"in_stock": "true"}).json()["results"]
    assert [row["item"] for row in in_stock] == [str(bearing.pk)]
    row = in_stock[0]
    assert (row["qty_on_hand"], row["qty_available"], row["average_cost"], row["value"]) == (
        "20.000",
        "20.000",
        "6.0000",
        "120.000",
    )


def test_lots_expiring_soon(api_client, storekeeper, grease, store):
    today = timezone.localdate()
    stock.receive(
        grease,
        store,
        Decimal(5),
        Decimal("12"),
        user=None,
        lot_number="A",
        expires_on=today + timedelta(days=10),
    )
    stock.receive(
        grease,
        store,
        Decimal(5),
        Decimal("12"),
        user=None,
        lot_number="B",
        expires_on=today + timedelta(days=90),
    )
    api_client.force_authenticate(storekeeper)
    rows = api_client.get(URL + "lots/", {"expiring_within": 30}).json()["results"]
    assert [row["number"] for row in rows] == ["A"]


def test_valuation_by_warehouse_and_category(
    api_client, storekeeper, bearing, store, annex, stocked
):
    stock.transfer(bearing, store, annex, Decimal(5), user=None)
    api_client.force_authenticate(storekeeper)
    by_warehouse = api_client.get(URL + "inventory/valuation/", {"by": "warehouse"}).json()
    assert {row["code"]: row["value"] for row in by_warehouse} == {
        "MAG-SFX": "90.000",
        "MAG-ELE": "30.000",
    }
    by_category = api_client.get(URL + "inventory/valuation/", {"by": "category"}).json()
    assert [(row["code"], row["value"]) for row in by_category] == [("ROU", "120.000")]


def test_valuation_by_machine_splits_exclusive_and_shared(
    api_client, storekeeper, site, bearing, grease, store, stocked, machine
):
    from apps.assets.models import BomLine
    from apps.assets.services import assets

    other = assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=machine.asset_class,
        code="PR-200",
        name="Presse 200 t",
    )
    BomLine.objects.create(asset=machine, item=bearing, installed_quantity=Decimal(2))
    BomLine.objects.create(asset=machine, item=grease, installed_quantity=Decimal(1))
    BomLine.objects.create(asset=other, item=grease, installed_quantity=Decimal(1))
    stock.receive(
        grease,
        store,
        Decimal(2),
        Decimal("10"),
        user=None,
        lot_number="L",
        expires_on=timezone.localdate() + timedelta(days=100),
    )
    api_client.force_authenticate(storekeeper)
    rows = {
        row["code"]: row
        for row in api_client.get(URL + "inventory/valuation/", {"by": "machine"}).json()
    }
    assert (rows["PR-400"]["exclusive_value"], rows["PR-400"]["shared_value"]) == (
        "120.000",
        "20.000",
    )
    assert rows["PR-400"]["value"] == "140.000"
    assert (rows["PR-200"]["exclusive_value"], rows["PR-200"]["shared_value"]) == (
        "0.000",
        "20.000",
    )


def test_rule_08_issue_from_the_stock_page_costs_the_work_order(
    api_client, storekeeper, bearing, store, stocked, work_order
):
    """Une sortie imputée à un OT depuis la page Stock devient une pièce de l'OT, à son coût."""
    response = post(
        api_client,
        storekeeper,
        "stock-movements/issue/",
        {
            "item": str(bearing.pk),
            "warehouse": str(store.pk),
            "quantity": "3",
            "work_order": str(work_order.pk),
        },
    )
    assert response.status_code == 200, response.data
    part = work_order.parts.get(item=bearing)
    assert (part.quantity_used, part.cost) == (3, Decimal("18.000"))
    work_order.refresh_from_db()
    assert work_order.parts_cost == Decimal("18.000")
    response = post(
        api_client,
        storekeeper,
        "stock-movements/return/",
        {
            "item": str(bearing.pk),
            "warehouse": str(store.pk),
            "quantity": "1",
            "work_order": str(work_order.pk),
        },
    )
    assert response.status_code == 201, response.data
    part.refresh_from_db()
    assert part.quantity_used == 2
