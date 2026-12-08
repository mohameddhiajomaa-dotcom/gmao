"""Propositions de réapprovisionnement et risques d'approvisionnement (lot 11.3, tâche 5)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.models import ReplenishmentPolicy
from apps.inventory.services import classification, replenishment, stock
from apps.purchasing import selectors
from apps.purchasing.models import PurchaseRequest, SupplierItem
from apps.purchasing.services import conditions
from apps.purchasing.services import requests as pr_services
from apps.work.models import WorkOrder, WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal
PROPOSALS = "/api/v1/replenishment/proposals/"


def _condition(item, supplier, rank=1, **fields):
    return conditions.save_supplier_item(
        SupplierItem(
            item=item, supplier=supplier, unit_price=D("10"), preference_rank=rank, **fields
        ),
        user=None,
    )


def _codes(rows):
    return {row["item_code"] for row in rows}


def test_rule_11_vital_item_with_one_supplier_is_single_source(org, make_item, local):
    pump = make_item("Pompe doseuse", criticality="VITAL")
    _condition(pump, local)
    risks = selectors.supply_risks(org)
    [row] = risks["single_source"]
    assert (row["item_code"], row["supplier_name"]) == (pump.code, local.name)


def test_rule_11_blocked_supplier_or_inactive_condition_does_not_count(
    org, make_item, local, make_supplier
):
    pump = make_item("Pompe doseuse", criticality="VITAL")
    _condition(pump, local)
    blocked = make_supplier("BLOQ", "Fournisseur bloqué", status="BLOCKED")
    _condition(pump, blocked, rank=2)
    inactive = make_supplier("INAC", "Condition inactive")
    _condition(pump, inactive, rank=3, is_active=False)
    assert _codes(selectors.supply_risks(org)["single_source"]) == {pump.code}
    other = make_supplier("AUTRE", "Second fournisseur")
    _condition(pump, other, rank=2)
    assert selectors.supply_risks(org)["single_source"] == []


def test_rule_11_non_vital_item_is_not_listed(org, make_item, local):
    _condition(make_item("Joint", criticality="IMPORTANT"), local)
    assert selectors.supply_risks(org)["single_source"] == []


def test_vital_item_without_approved_supplier(org, make_item, make_supplier):
    pump = make_item("Pompe doseuse", criticality="VITAL")
    make_item("Joint standard")  # non vital : pas un risque
    assert _codes(selectors.supply_risks(org)["no_approved_supplier"]) == {pump.code}
    _condition(pump, make_supplier("EVAL", "En évaluation", status="UNDER_EVALUATION"))
    assert _codes(selectors.supply_risks(org)["no_approved_supplier"]) == {pump.code}
    _condition(pump, make_supplier("OK", "Agréé"), rank=2)
    assert selectors.supply_risks(org)["no_approved_supplier"] == []


def test_long_import_lead_time(org, make_item, importer, local):
    seal = make_item("Garniture mécanique")
    _condition(seal, importer, lead_time_days=75)
    short = make_item("Courroie")
    _condition(short, local, lead_time_days=10)
    [row] = selectors.supply_risks(org)["long_lead_time"]
    assert (row["item_code"], row["lead_time_days"], row["is_import"]) == (seal.code, 75, True)


# Propositions


@pytest.fixture
def approved_order(work_order):
    WorkOrder.objects.filter(pk=work_order.pk).update(
        base_state="APPROVED", planned_start=timezone.now() + timedelta(days=5)
    )
    work_order.refresh_from_db()
    return work_order


def _thresholds(item, store, admin, quantity, **values):
    stock.receive(item, store, D(quantity), D(10), user=None)
    line = stock.line_for(item, store)
    policy, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
    replenishment.force(policy, user=admin, **values)
    return line


@pytest.fixture
def scenario(make_item, store, admin, approved_order, local):
    reorder = make_item("Roulement 6205")
    _condition(reorder, local)
    _thresholds(reorder, store, admin, 4, safety_stock=D(2), reorder_point=D(10), max_qty=D(30))
    calendar = make_item("Filtre à huile")
    classification.set_policy(calendar, user=admin, supply_policy="CALENDAR")
    _thresholds(calendar, store, admin, 5, order_up_to=D(20), review_period_days=30)
    vital = make_item("Capteur de niveau", criticality="VITAL")
    _thresholds(vital, store, admin, 1, safety_stock=D(3), reorder_point=D(5), max_qty=D(10))
    jit = make_item("Garniture")
    classification.set_policy(jit, user=admin, supply_policy="JUST_IN_TIME")
    resources.save_part(
        WorkOrderPart(work_order=approved_order, item=jit, quantity_planned=D(2)), user=admin
    )
    belt = make_item("Courroie spéciale", stock_policy="NON_STOCKED")
    resources.save_part(
        WorkOrderPart(work_order=approved_order, item=belt, quantity_planned=D(1)), user=admin
    )
    return {"reorder": reorder, "calendar": calendar, "vital": vital, "jit": jit, "belt": belt}


def test_proposals_cover_each_policy_with_its_reason(api_client, storekeeper, scenario):
    api_client.force_authenticate(storekeeper)
    response = api_client.get(PROPOSALS)
    assert response.status_code == 200, response.data
    rows = {row["item_code"]: row for row in response.data}
    codes = {name: item.code for name, item in scenario.items()}
    assert rows[codes["reorder"]]["reason"] == "REORDER_POINT"
    assert rows[codes["reorder"]]["proposed_qty"] == "26.000"  # 30 − 4
    assert rows[codes["reorder"]]["main_supplier_name"] == "Sotu Roulements"
    assert rows[codes["calendar"]]["reason"] == "CALENDAR"
    assert rows[codes["calendar"]]["proposed_qty"] == "15.000"
    assert rows[codes["vital"]]["reason"] == "SAFETY_STOCK"
    assert rows[codes["vital"]]["urgent"] is True
    assert rows[codes["jit"]]["reason"] == "JUST_IN_TIME"
    assert rows[codes["jit"]]["needed_by"] is not None
    assert rows[codes["belt"]]["reason"] == "ON_DEMAND"
    assert all(row["open_request"] is None for row in rows.values())
    only = api_client.get(PROPOSALS, {"policy": "CALENDAR"}).data
    assert _codes(only) == {codes["calendar"]}


def test_create_requests_groups_by_site_and_skips_open_ones(
    api_client, storekeeper, scenario, site, store, leader
):
    open_one = pr_services.create_request(
        user=leader,
        site=site,
        lines=[{"item": scenario["vital"], "quantity": D(5), "warehouse": store}],
        priority="URGENT",
    )
    api_client.force_authenticate(storekeeper)
    rows = api_client.get(PROPOSALS).data
    vital_row = next(row for row in rows if row["item_code"] == scenario["vital"].code)
    assert vital_row["open_request"]["code"] == open_one.code
    keys = [row["key"] for row in rows]
    response = api_client.post(f"{PROPOSALS}create-requests/", {"keys": keys}, format="json")
    assert response.status_code == 201, response.data
    created = PurchaseRequest.objects.exclude(pk=open_one.pk)
    # Une DA par origine (même site) : point de commande, calendaire, juste-à-temps, à la demande.
    assert sorted(created.values_list("origin", flat=True)) == [
        "CALENDAR",
        "JUST_IN_TIME",
        "ON_DEMAND",
        "REORDER",
    ]
    assert all(request.status == "DRAFT" for request in created)
    assert len(response.data) == 4
    # Un second envoi ne crée rien : toutes les lignes ont une DA ouverte.
    again = api_client.post(f"{PROPOSALS}create-requests/", {"keys": keys}, format="json")
    assert again.status_code == 201 and again.data == []
    assert PurchaseRequest.objects.count() == 5


def test_endpoint_rights(api_client, make_member, site, buyer, storekeeper):
    technician = make_member("technician", site)
    api_client.force_authenticate(technician)
    assert api_client.get(PROPOSALS).status_code == 403
    assert api_client.get("/api/v1/supply-risks/").status_code == 403
    assert (
        api_client.post(f"{PROPOSALS}create-requests/", {"keys": []}, format="json").status_code
        == 403
    )
    api_client.force_authenticate(buyer)
    response = api_client.get("/api/v1/supply-risks/")
    assert response.status_code == 200
    assert set(response.data) == {"single_source", "no_approved_supplier", "long_lead_time"}
    api_client.force_authenticate(storekeeper)
    assert api_client.get(PROPOSALS).status_code == 200


def test_a_line_covered_by_an_order_on_the_way_is_still_proposed(api_client, storekeeper, scenario):
    """Retour du 2026-11-16 (point 12) : la ligne reste proposée, l'en-commande est affiché."""
    from apps.inventory.models import ItemStock

    ItemStock.objects.filter(item=scenario["reorder"]).update(qty_on_order=D(2))
    api_client.force_authenticate(storekeeper)
    row = next(
        row
        for row in api_client.get(PROPOSALS).data
        if row["item_code"] == scenario["reorder"].code
    )
    assert (row["qty_on_order"], row["proposed_qty"], row["open_request"]) == (
        "2.000",
        "24.000",
        None,
    )


def test_reading_proposals_creates_no_stock_line(api_client, storekeeper, scenario):
    """Défaut laissé de côté (corrigé) : lire les propositions ne crée aucune ligne de stock."""
    from apps.inventory.models import ItemStock

    # La pièce juste-à-temps n'a pas (plus) de ligne dans le magasin principal.
    ItemStock.objects.filter(item=scenario["jit"]).delete()
    before = ItemStock.objects.count()
    api_client.force_authenticate(storekeeper)
    rows = api_client.get(PROPOSALS).data
    assert any(row["item_code"] == scenario["jit"].code for row in rows)
    assert ItemStock.objects.count() == before


def test_proposals_query_count_does_not_grow_with_lines(
    api_client, storekeeper, scenario, make_item, store, admin, local
):
    """Défaut laissé de côté (corrigé) : propositions calculées en lots, pas ligne par ligne."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    api_client.force_authenticate(storekeeper)
    with CaptureQueriesContext(connection) as few:
        assert api_client.get(PROPOSALS).status_code == 200
    for index in range(6):
        item = make_item(f"Roulement {index}")
        _condition(item, local)
        _thresholds(item, store, admin, 4, safety_stock=D(2), reorder_point=D(10), max_qty=D(30))
    with CaptureQueriesContext(connection) as many:
        rows = api_client.get(PROPOSALS).data
    assert len(rows) >= 11
    assert len(many.captured_queries) <= len(few.captured_queries) + 2
