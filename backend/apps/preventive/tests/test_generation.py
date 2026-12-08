"""Génération des OT préventifs et réarmement (lot 16.1)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.models import Meter
from apps.assets.services import meters
from apps.inventory.services import stock
from apps.preventive.services import generation, plans
from apps.preventive.tests.conftest import make_plan
from apps.work.models import BaseState, WorkOrder

pytestmark = pytest.mark.django_db
TODAY = timezone.localdate()


def test_generated_order_is_approved_with_the_kit_reserved(
    site, machine, gamme, prev, motor, store
):
    plan = make_plan(site, machine, gamme, prev)
    [work_order] = generation.generate_due(TODAY)
    assert (work_order.base_state, work_order.pm_plan, work_order.pm_due_date) == (
        BaseState.APPROVED,
        plan,
        TODAY,
    )
    assert work_order.title == "Visite mensuelle presse"
    assert work_order.tasks.count() == 2
    assert work_order.requires_loto
    assert "Consigner" in work_order.description
    part = work_order.parts.get()
    assert part.quantity_planned == Decimal(1)
    assert stock.line_for(motor, store).qty_reserved == Decimal(1)
    assert work_order.required_skills.get().min_level == 2
    assert work_order.status_history.last().comment.startswith("Généré par le plan")


def test_lead_time(site, machine, gamme, prev):
    make_plan(site, machine, gamme, prev, anchor=TODAY + timedelta(days=10))
    assert generation.generate_due(TODAY) == []
    assert len(generation.generate_due(TODAY + timedelta(days=3))) == 1


def test_no_duplicate_and_skip_if_open(site, machine, gamme, prev):
    make_plan(site, machine, gamme, prev)
    assert len(generation.generate_due(TODAY)) == 1
    assert generation.generate_due(TODAY) == []
    assert generation.generate_due(TODAY + timedelta(days=40)) == []  # l'OT précédent est ouvert
    assert WorkOrder.objects.filter(pm_plan__isnull=False).count() == 1


def test_suspended_plan_does_not_generate(site, machine, gamme, prev):
    plan = make_plan(site, machine, gamme, prev)
    plans.set_status(plan, "SUSPENDED")
    assert generation.generate_due(TODAY) == []


def test_meter_reading_generates(site, machine, gamme, prev):
    hours = meters.save_meter(
        Meter(asset=machine, code="H", name="Heures", meter_type="RUNNING_HOURS")
    )
    meters.add_reading(hours, value=Decimal(100), read_at=timezone.now() - timedelta(days=2))
    hours.refresh_from_db()
    make_plan(
        site,
        machine,
        gamme,
        prev,
        triggers=[
            {
                "trigger_type": "METER",
                "meter": hours,
                "meter_interval": Decimal(500),
                "last_meter_value": Decimal(100),
            },
        ],
    )
    assert not WorkOrder.objects.filter(pm_plan__isnull=False).exists()
    meters.add_reading(hours, value=Decimal(610))
    assert WorkOrder.objects.filter(pm_plan__isnull=False).count() == 1


def test_closure_rearms_and_cancellation_does_not(site, machine, gamme, prev, manager_user):
    plan = make_plan(site, machine, gamme, prev)
    [first] = generation.generate_due(TODAY)
    WorkOrder.objects.filter(pk=first.pk).update(base_state=BaseState.CLOSED)
    first.refresh_from_db()
    generation.on_closed(first, manager_user, BaseState.COMPLETED)
    plan.refresh_from_db()
    assert plan.last_completed_on == TODAY
    assert plan.next_due_date > TODAY
    [second] = generation.generate_due(plan.next_due_date)
    WorkOrder.objects.filter(pk=second.pk).update(base_state=BaseState.CANCELLED)
    plan.refresh_from_db()
    assert plan.last_completed_on == TODAY
    third = generation.generate_due(second.pm_due_date + timedelta(days=1))
    assert third == []  # l'échéance annulée est sautée : le plan passe à la suivante
