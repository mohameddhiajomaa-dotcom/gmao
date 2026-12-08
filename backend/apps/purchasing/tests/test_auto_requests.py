"""DA automatiques (lot 11.3, tâche 3) : point de commande (règle 9), méthode calendaire,
pièce vitale sous son stock de sécurité (règle 10). Toutes naissent en brouillon."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.models import CostCenter, Notification, UnitOfMeasure
from apps.inventory.models import ItemStock, ReplenishmentPolicy
from apps.inventory.services import classification, replenishment, stock
from apps.people.models import Employee
from apps.purchasing.models import PurchaseRequest
from apps.purchasing.services import auto_requests
from apps.work.models import WorkOrder, WorkOrderPart
from apps.work.services import resources

pytestmark = pytest.mark.django_db
D = Decimal


@pytest.fixture
def cost_center(site):
    return CostCenter.objects.create(site=site, code="CC-ENT", name="Entretien")


@pytest.fixture
def line(bearing, store, condition, storekeeper, admin):
    """20 roulements en stock ; seuils forcés : SS 2, point de commande 10, max 30."""
    stock.receive(bearing, store, D(20), D(18), user=None)
    line = stock.line_for(bearing, store)
    policy, _created = ReplenishmentPolicy.objects.get_or_create(item_stock=line)
    replenishment.force(
        policy,
        user=admin,
        safety_stock=D(2),
        reorder_point=D(10),
        max_qty=D(30),
        order_qty_rule="UP_TO_MAX",
    )
    return line


def _issue(item, warehouse, qty, cost_center, capture):
    with capture(execute=True):
        stock.issue(item, warehouse, D(qty), user=None, cost_center=cost_center)


def _requests(origin=None):
    rows = PurchaseRequest.objects.all()
    return rows.filter(origin=origin) if origin else rows


def test_rule_09_reorder_point_creates_a_draft_request(
    line, bearing, store, local, cost_center, admin, django_capture_on_commit_callbacks
):
    _issue(bearing, store, 12, cost_center, django_capture_on_commit_callbacks)
    [request] = _requests()
    assert (request.origin, request.status, request.priority) == ("REORDER", "DRAFT", "NORMAL")
    assert request.preferred_supplier == local
    assert request.requested_by == admin  # pas de responsable du magasin : un administrateur
    [row] = request.lines.all()
    assert (row.item, row.warehouse, row.quantity) == (bearing, store, D(22))  # 30 − 8


def test_rule_09_no_second_request_while_one_is_open(
    line, bearing, store, cost_center, django_capture_on_commit_callbacks
):
    _issue(bearing, store, 12, cost_center, django_capture_on_commit_callbacks)
    _issue(bearing, store, 2, cost_center, django_capture_on_commit_callbacks)
    assert _requests().count() == 1


def test_rule_09_quantity_on_order_counts_as_open(
    line, bearing, store, cost_center, django_capture_on_commit_callbacks
):
    ItemStock.objects.filter(pk=line.pk).update(qty_on_order=D(1))
    _issue(bearing, store, 12, cost_center, django_capture_on_commit_callbacks)
    assert not _requests().exists()


def test_rule_09_quantity_is_the_eoq_at_least_the_supplier_minimum(
    line, bearing, store, condition, cost_center, django_capture_on_commit_callbacks
):
    ReplenishmentPolicy.objects.filter(item_stock=line).update(order_qty_rule="EOQ", eoq=D(15))
    _issue(bearing, store, 12, cost_center, django_capture_on_commit_callbacks)
    assert _requests().get().lines.get().quantity == D(15)
    PurchaseRequest.objects.update(status="CANCELLED")
    condition.min_order_qty = D(40)
    condition.save()
    _issue(bearing, store, 1, cost_center, django_capture_on_commit_callbacks)
    assert _requests().filter(status="DRAFT").get().lines.get().quantity == D(40)


def test_rule_09_reservation_can_trigger(
    line, bearing, store, work_order, admin, django_capture_on_commit_callbacks
):
    WorkOrder.objects.filter(pk=work_order.pk).update(base_state="APPROVED")
    work_order.refresh_from_db()
    with django_capture_on_commit_callbacks(execute=True):
        resources.save_part(
            WorkOrderPart(work_order=work_order, item=bearing, quantity_planned=D(15)),
            user=admin,
        )
    line.refresh_from_db()
    assert line.qty_available == D(5)
    assert _requests("REORDER").count() == 1


def test_rule_09_other_policies_are_ignored(
    line, bearing, store, admin, cost_center, django_capture_on_commit_callbacks
):
    classification.set_policy(bearing, user=admin, supply_policy="CALENDAR")
    _issue(bearing, store, 12, cost_center, django_capture_on_commit_callbacks)
    assert not _requests().exists()


def _calendar(line, bearing, admin, *, reviewed_days_ago):
    classification.set_policy(bearing, user=admin, supply_policy="CALENDAR")
    policy = ReplenishmentPolicy.objects.get(item_stock=line)
    replenishment.force(policy, user=admin, order_up_to=D(30), review_period_days=30)
    today = timezone.localdate()
    ReplenishmentPolicy.objects.filter(pk=policy.pk).update(
        last_reviewed_on=today - timedelta(days=reviewed_days_ago)
    )
    return policy, today


def test_calendar_orders_up_to_the_level_on_its_review_day(line, bearing, store, admin):
    policy, today = _calendar(line, bearing, admin, reviewed_days_ago=30)
    assert auto_requests.calendar_review(today) == 1
    [request] = _requests()
    assert (request.origin, request.status) == ("CALENDAR", "DRAFT")
    assert request.lines.get().quantity == D(10)  # 30 − 20
    policy.refresh_from_db()
    assert policy.last_reviewed_on == today
    assert auto_requests.calendar_review(today) == 0


def test_calendar_does_nothing_before_its_day_and_records_the_review(line, bearing, store, admin):
    policy, today = _calendar(line, bearing, admin, reviewed_days_ago=10)
    assert auto_requests.calendar_review(today) == 0
    policy.refresh_from_db()
    assert policy.last_reviewed_on == today - timedelta(days=10)
    stock.receive(bearing, store, D(20), D(18), user=None)  # 40 > 30 : rien à commander
    ReplenishmentPolicy.objects.filter(pk=policy.pk).update(
        last_reviewed_on=today - timedelta(days=31)
    )
    assert auto_requests.calendar_review(today) == 0
    policy.refresh_from_db()
    assert policy.last_reviewed_on == today
    assert not _requests().exists()


@pytest.fixture
def vital(line, bearing, admin):
    bearing.criticality = "VITAL"
    bearing.save(update_fields=["criticality"])
    replenishment.force(
        ReplenishmentPolicy.objects.get(item_stock=line), user=admin, safety_stock=D(5)
    )
    return bearing


def _alerts():
    return Notification.objects.filter(event_type="SAFETY_STOCK")


def test_rule_10_vital_item_below_safety_stock_alerts_and_requests_urgently(
    vital, store, local, cost_center, storekeeper, buyer, manager, leader,
    django_capture_on_commit_callbacks,
):  # fmt: skip
    _issue(vital, store, 17, cost_center, django_capture_on_commit_callbacks)
    [request] = _requests()
    assert (request.origin, request.priority, request.status) == (
        "SAFETY_STOCK",
        "URGENT",
        "DRAFT",
    )
    assert request.preferred_supplier == local
    recipients = set(_alerts().values_list("recipient", flat=True))
    assert recipients == {storekeeper.pk, buyer.pk, manager.pk}
    assert _alerts().first().title.startswith("URGENT")


def test_rule_10_alert_once_until_back_above(
    vital, store, cost_center, storekeeper, django_capture_on_commit_callbacks
):
    _issue(vital, store, 17, cost_center, django_capture_on_commit_callbacks)
    _issue(vital, store, 1, cost_center, django_capture_on_commit_callbacks)
    assert _alerts().count() == 1
    with django_capture_on_commit_callbacks(execute=True):
        stock.receive(vital, store, D(10), D(18), user=None)
    _issue(vital, store, 9, cost_center, django_capture_on_commit_callbacks)
    assert _alerts().count() == 2


def test_rule_10_no_second_urgent_request(
    vital, store, cost_center, storekeeper, django_capture_on_commit_callbacks
):
    _issue(vital, store, 17, cost_center, django_capture_on_commit_callbacks)
    with django_capture_on_commit_callbacks(execute=True):
        stock.receive(vital, store, D(10), D(18), user=None)
    _issue(vital, store, 9, cost_center, django_capture_on_commit_callbacks)
    assert _requests("SAFETY_STOCK").count() == 1
    assert _requests().count() == 1


def test_requester_falls_back(store, site, org, admin, make_member):
    """Retour du 2026-11-16 (point 9) : le responsable du magasin, sinon un administrateur ;
    le magasinier n'est plus demandeur."""
    assert auto_requests.requester(store) == admin
    make_member("storekeeper", site)
    assert auto_requests.requester(store) == admin
    boss = make_member("technician", site)
    store.manager = Employee.objects.create(
        organisation=org, site=site, employee_number="M1", first_name="A", last_name="B", user=boss
    )
    store.save()
    assert auto_requests.requester(store) == boss


def test_order_quantity_rounds_up_to_whole_packs(line, bearing, condition):
    """Retour du 2026-11-16 (point 8) : conditionnement du fournisseur principal, en unités
    d'achat converties en unités de sortie."""
    policy = ReplenishmentPolicy.objects.get(item_stock=line)
    ItemStock.objects.filter(pk=line.pk).update(qty_reserved=D(12))  # disponible 8
    line.refresh_from_db()
    assert auto_requests.order_quantity(policy, line) == D(22)  # 30 − 8
    condition.pack_quantity = D(10)
    condition.save()
    assert auto_requests.order_quantity(policy, line) == D(30)
    box = UnitOfMeasure.objects.get(organisation=bearing.organisation, code="boîte")
    bearing.purchase_unit = box
    bearing.purchase_factor = D(2)  # 1 boîte = 2 pièces
    bearing.save(update_fields=["purchase_unit", "purchase_factor"])
    condition.purchase_unit = box  # le fournisseur vend par boîte
    condition.pack_quantity = D(5)
    condition.min_order_qty = D(20)
    condition.save()
    line.refresh_from_db()
    assert auto_requests.order_quantity(policy, line) == D(40)  # minimum 20 × 2
    packing = auto_requests.packaging(line.item)
    assert (packing["pack_stock_qty"], packing["min_stock_qty"]) == (D(10), D(40))
    assert packing["purchase_unit"] == "boîte"


def test_rule_09_first_check_computes_and_applies_thresholds(
    bearing, store, cost_center, admin, django_capture_on_commit_callbacks
):
    """Point 4 : une ligne jamais réglée reçoit ses seuils au premier contrôle."""
    now = timezone.now()
    stock.receive(bearing, store, D(60), D(18), user=None, performed_at=now - timedelta(days=400))
    for day in range(10):
        stock.issue(
            bearing,
            store,
            D(5),
            user=None,
            cost_center=cost_center,
            performed_at=now - timedelta(days=20 - day),
        )
    _issue(bearing, store, 8, cost_center, django_capture_on_commit_callbacks)
    policy = ReplenishmentPolicy.objects.get(item_stock__item=bearing)
    assert policy.reorder_point == D(4) and policy.applied_at is not None
    assert _requests("REORDER").count() == 1


def test_checks_run_after_commit_only(
    line, bearing, store, cost_center, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=False) as callbacks:
        stock.issue(bearing, store, D(12), user=None, cost_center=cost_center)
    assert not _requests().exists()
    for callback in callbacks:
        callback()
    assert _requests().count() == 1


def test_replenishment_tab_shows_the_packaging(api_client, line, condition, storekeeper):
    """Point 8 : l'onglet montre le conditionnement du fournisseur principal et la quantité
    qui serait commandée."""
    condition.pack_quantity = D(10)
    condition.min_order_qty = D(20)
    condition.save()
    api_client.force_authenticate(storekeeper)
    data = api_client.get(f"/api/v1/stock/{line.pk}/replenishment/").data
    packing = data["packaging"]
    assert packing["supplier_name"] == "Sotu Roulements"
    assert (packing["pack_quantity"], packing["min_order_qty"]) == ("10.000", "20.000")
    assert (packing["pack_stock_qty"], packing["min_stock_qty"]) == ("10.000", "20.000")
    assert data["next_order_qty"] == "20.000"  # 30 − 20 = 10, minimum 20
