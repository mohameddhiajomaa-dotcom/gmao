import pytest

from apps.assets.seed import seed_assets
from apps.core.models import User
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.models import Employee
from apps.people.seed import seed_people, seed_rates
from apps.work.api.orders import WorkOrderFilter
from apps.work.models import TimeEntry, WorkOrder, WorkRequest
from apps.work.seed import seed_work
from apps.work.selectors import visible_requests

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_items(org)
    seed_assets(org)
    seed_people(org)
    seed_rates(org)
    return org


def test_the_work_seed_creates_today_s_requests_and_work_orders_once(org):
    summary = seed_work(org)
    assert summary == "10 demandes, 8 ordres de travail en cours"
    assert seed_work(org) == summary
    requests = WorkRequest.objects.filter(organisation=org)
    assert sorted(requests.values_list("status", flat=True)) == sorted(
        ["SUBMITTED"] * 4 + ["REJECTED", "MERGED"] + ["CONVERTED"] * 4
    )
    assert requests.get(status="REJECTED").rejection_reason == "Doublon de la demande précédente"
    assert requests.filter(status="SUBMITTED", urgency="URGENT", asset__code="CP-01").exists()
    assert requests.filter(requested_by__email="demandeur@demo.gmao").exists()
    states = sorted(WorkOrder.objects.filter(organisation=org).values_list("base_state", flat=True))
    assert states == sorted(
        ["DRAFT", "WAITING_APPROVAL", "APPROVED", "APPROVED", "PLANNED", "WAITING_PARTS"]
        + ["IN_PROGRESS"] * 2
    )
    assert not TimeEntry.objects.filter(ended_at__isnull=True).exists()


def test_the_technician_works_on_the_broken_press(org):
    seed_work(org)
    technician = Employee.objects.get(organisation=org, user__email="technicien@demo.gmao")
    mine = WorkOrder.objects.filter(WorkOrderFilter.involving(technician.pk)).distinct()
    press = mine.get(asset__code="PR-630")
    assert press.base_state == "IN_PROGRESS"
    assert press.team.code == "EQ-MEC"
    assert (press.tasks.count(), press.tasks.exclude(result="").count()) == (3, 1)
    assert press.time_entries.get().hours == 1.5
    assert press.parts.filter(quantity_used__gt=0).exists()
    assert press.labor_cost > 0
    assert press.production_stopped and press.downtime_start is not None


def test_the_manager_has_four_requests_to_triage(org):
    seed_work(org)
    manager = User.objects.get(email="responsable@demo.gmao")
    assert visible_requests(manager).filter(status="SUBMITTED").count() == 4


def test_each_status_change_is_in_the_history(org):
    seed_work(org)
    for work_order in WorkOrder.objects.filter(organisation=org):
        history = list(work_order.status_history.order_by("changed_at", "id"))
        assert history[0].from_status is None
        assert history[-1].to_status_id == work_order.status_id
    waiting = WorkOrder.objects.get(organisation=org, base_state="WAITING_PARTS")
    assert waiting.status_history.last().comment == "Joint de vérin commandé"
    assert waiting.asset.code == "PR-400"


def test_the_storekeeper_has_parts_to_prepare(org):
    """Lot 7.2 : des pièces prévues, pas encore sorties, sur des OT approuvés ou planifiés."""
    from django.db.models import F

    from apps.assets.seed import seed_bom
    from apps.work.models import WorkOrderPart

    seed_bom(org)  # comme `seed_demo`, qui crée les nomenclatures avant les OT
    seed_work(org)
    to_prepare = WorkOrderPart.objects.filter(
        work_order__organisation=org,
        work_order__base_state__in=["APPROVED", "PLANNED"],
        quantity_used__lt=F("quantity_planned"),
    )
    assert to_prepare.count() >= 2
    assert to_prepare.values("work_order").distinct().count() >= 2
    count = to_prepare.count()
    seed_work(org)
    assert to_prepare.count() == count
