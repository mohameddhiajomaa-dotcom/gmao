from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Company, LookupValue, UnitOfMeasure
from apps.inventory.services import categories, items
from apps.work.models import (
    BaseState,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderPart,
    WorkOrderService,
)
from apps.work.services import costs, labor, resources

pytestmark = pytest.mark.django_db
S = BaseState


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
        reference_cost=Decimal("12.400"),
    )


@pytest.fixture
def provider(org):
    return Company.objects.create(
        organisation=org,
        code="TI-00009",
        name="Hydraulique Sfax Services",
        types=["SERVICE_PROVIDER"],
    )


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


def test_a_catalogue_part_freezes_its_reference_cost(started, manager_user, seal):
    part = resources.save_part(
        WorkOrderPart(
            work_order=started, item=seal, quantity_planned=Decimal("2"), quantity_used=Decimal("2")
        ),
        user=manager_user,
    )
    assert (part.unit_cost, part.cost) == (Decimal("12.400"), Decimal("24.800"))
    seal.reference_cost = Decimal("15")
    seal.save()
    part.quantity_used = Decimal("3")
    part = resources.save_part(part, user=manager_user)
    assert (part.unit_cost, part.cost) == (Decimal("12.400"), Decimal("37.200"))


def test_a_part_outside_the_catalogue(started, manager_user):
    with pytest.raises(ValidationError) as error:
        resources.save_part(
            WorkOrderPart(work_order=started, quantity_used=Decimal("1")), user=manager_user
        )
    assert "description" in error.value.message_dict
    part = resources.save_part(
        WorkOrderPart(
            work_order=started,
            description="Flexible sur mesure",
            quantity_used=Decimal("1"),
            unit_cost=Decimal("30"),
        ),
        user=manager_user,
    )
    assert part.cost == Decimal("30.000")


def test_a_blocked_company_is_refused(started, manager_user, provider):
    provider.status = "BLOCKED"
    provider.save()
    with pytest.raises(ValidationError) as error:
        resources.save_service(
            WorkOrderService(work_order=started, company=provider, description="Rectification"),
            user=manager_user,
        )
    assert error.value.message_dict["company"] == ["Ce tiers est bloqué."]


def test_actual_costs_follow_every_entry(
    started, manager_user, technician, seal, provider, mec_rates, make_employee
):
    labor.add_time_entry(
        started,
        user=manager_user,
        employee=technician,
        started_at=timezone.now() - timedelta(hours=3),
        hours=Decimal("2"),
    )
    resources.save_part(
        WorkOrderPart(work_order=started, item=seal, quantity_used=Decimal("2")), user=manager_user
    )
    resources.save_service(
        WorkOrderService(
            work_order=started,
            company=provider,
            description="Rectification",
            actual_cost=Decimal("100"),
        ),
        user=manager_user,
    )
    started.refresh_from_db()
    assert (started.labor_cost, started.parts_cost, started.service_cost, started.total_cost) == (
        Decimal("37.000"),
        Decimal("24.800"),
        Decimal("100.000"),
        Decimal("161.800"),
    )
    assert started.labor_cost_incomplete is False
    helper = make_employee("M0050", "Sami", "Gharsallah", trades=[])
    labor.add_time_entry(
        started,
        user=manager_user,
        employee=helper,
        started_at=timezone.now() - timedelta(hours=3),
        hours=Decimal("1"),
    )
    started.refresh_from_db()
    assert started.labor_cost_incomplete is True


def test_the_production_loss_uses_the_machine_downtime_cost(make_wo, component, manager_user):
    start = timezone.now() - timedelta(hours=5)
    wo = make_wo(
        asset=component,
        production_stopped=True,
        downtime_start=start,
        downtime_end=start + timedelta(hours=3),
    )
    assert wo.production_loss == Decimal("2550.000")
    open_stop = make_wo(asset=component, production_stopped=True, downtime_start=start)
    assert open_stop.production_loss is None


def test_the_estimated_cost(make_wo, manager_user, trades, technician, seal, provider, mec_rates):
    wo = make_wo(planned_start=timezone.now() + timedelta(days=1))
    labor.save_assignment(
        WorkOrderAssignment(
            work_order=wo, trade=trades["MEC"], planned_hours=Decimal("4"), headcount=2
        ),
        user=manager_user,
    )
    labor.save_assignment(
        WorkOrderAssignment(
            work_order=wo, trade=trades["MEC"], employee=technician, planned_hours=Decimal("3")
        ),
        user=manager_user,
    )
    resources.save_part(
        WorkOrderPart(work_order=wo, item=seal, quantity_planned=Decimal("2")), user=manager_user
    )
    resources.save_service(
        WorkOrderService(
            work_order=wo,
            company=provider,
            description="Rectification",
            estimated_cost=Decimal("200"),
        ),
        user=manager_user,
    )
    wo.refresh_from_db()
    # 4 h × 2 × 18,500 + 3 h × 18,500 + 2 × 12,400 + 200
    assert wo.estimated_cost == Decimal("428.300")
    summary = costs.summary(wo)
    assert summary["planned"]["total"] == Decimal("428.300")
    assert summary["actual"]["total"] == Decimal("0.000")


def test_tools(started, manager_user, org):
    wrench = LookupValue.objects.get(organisation=org, domain="tool", code="CLE_DYN")
    tool = resources.save_tool(
        resources.WorkOrderTool(work_order=started, tool=wrench, quantity=1), user=manager_user
    )
    assert tool.tool == wrench
    other = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    with pytest.raises(ValidationError) as error:
        resources.save_tool(
            resources.WorkOrderTool(work_order=started, tool=other, quantity=1), user=manager_user
        )
    assert "tool" in error.value.message_dict


def test_a_closed_work_order_has_read_only_resources(
    started, manager_user, move, improvement, seal
):
    # Amélioratif : la règle 1 (correctifs, lot 6.2) n'interfère pas avec ce test.
    WorkOrder.objects.filter(pk=started.pk).update(wo_type=improvement)
    closed = move(started, manager_user, S.COMPLETED, S.CLOSED)
    with pytest.raises(BusinessRuleError) as error:
        resources.save_part(
            WorkOrderPart(work_order=closed, item=seal, quantity_used=Decimal("1")),
            user=manager_user,
        )
    assert error.value.code == "locked"


def test_the_costs_endpoint_and_rights(
    api_client, started, manager_user, seal, make_member, site, technician_user
):
    # Quantité déclarée au coût de référence : article non stocké (une pièce stockée sort du
    # magasin, lot 8 — voir test_parts_stock).
    type(seal).objects.filter(pk=seal.pk).update(stock_policy="NON_STOCKED")
    seal.refresh_from_db()
    part = resources.save_part(
        WorkOrderPart(work_order=started, item=seal, quantity_used=Decimal("1")), user=manager_user
    )
    api_client.force_authenticate(make_member("storekeeper", site))
    body = api_client.get(f"/api/v1/work-orders/{started.id}/costs/").json()
    assert set(body) >= {"planned", "actual", "production_loss", "downtime_hours", "incomplete"}
    assert body["actual"]["parts"] == "12.400"
    url = f"/api/v1/work-orders/{started.id}/parts/{part.id}/"
    assert api_client.patch(url, {"quantity_used": "2"}, format="json").status_code == 403
    api_client.force_authenticate(technician_user)
    response = api_client.patch(url, {"quantity_used": "2"}, format="json")
    assert response.status_code == 200, response.json()
    assert response.json()["cost"] == "24.800"


def test_the_executor_records_the_downtime(api_client, started, technician_user):
    api_client.force_authenticate(technician_user)
    start = timezone.now() - timedelta(hours=4)
    response = api_client.patch(
        f"/api/v1/work-orders/{started.id}/downtime/",
        {
            "production_stopped": True,
            "downtime_start": start.isoformat(),
            "downtime_end": (start + timedelta(hours=2)).isoformat(),
        },
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["downtime_hours"] == 2.0
    assert response.json()["production_loss"] == "1700.000"
