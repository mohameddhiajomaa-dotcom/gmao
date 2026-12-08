"""Bloc 3.2 (E58) : fenêtre d'opportunité — une préventive due bientôt (ou en retard) est
réalisée pendant l'OT correctif ; ancrage gardé ou recalé."""

from datetime import timedelta

import pytest

from apps.preventive.models import PMOpportunity
from apps.preventive.services import generation, opportunity, plans
from apps.preventive.services.schedule import add_months
from apps.work.models import BaseState, WorkOrder, WorkOrderTask

from .conftest import TODAY, make_plan

pytestmark = pytest.mark.django_db
S = BaseState


@pytest.fixture
def soon(site, machine, gamme, prev):
    """Plan mensuel « Date fixe » dû dans 2 jours, marge de 2 jours."""
    plan = make_plan(site, machine, gamme, prev, anchor=TODAY + timedelta(days=2))
    return plans.set_opportunity(plan, days=2, meter=None)


@pytest.fixture
def breakdown(make_wo, technician):
    return make_wo(lead_employee=technician)


def codes(work_order):
    return [row.code for row in opportunity.candidates(work_order)]


def test_a_plan_due_within_its_margin_is_proposed(soon, breakdown):
    (row,) = opportunity.candidates(breakdown)
    assert (row.code, row.due_date, row.days_left, row.overdue) == (
        "PM-PRS",
        TODAY + timedelta(days=2),
        2,
        False,
    )


def test_without_margin_nothing_before_the_due_date(site, machine, gamme, prev, breakdown):
    make_plan(site, machine, gamme, prev, anchor=TODAY + timedelta(days=2))
    assert codes(breakdown) == []


def test_an_overdue_plan_is_always_proposed(site, machine, gamme, prev, breakdown):
    make_plan(site, machine, gamme, prev, anchor=TODAY - timedelta(days=3))
    (row,) = opportunity.candidates(breakdown)
    assert row.overdue


def test_a_started_preventive_order_removes_the_proposal(soon, breakdown):
    order = generation.create_order(soon, soon.next_due_date)
    WorkOrder.objects.filter(pk=order.pk).update(base_state=S.IN_PROGRESS)
    assert codes(breakdown) == []


def test_a_pending_generated_order_is_proposed(soon, breakdown):
    due = soon.next_due_date
    generation.create_order(soon, due)
    plans.refresh(soon)  # l'échéance générée passe dans l'historique du plan
    assert soon.next_due_date > due
    (row,) = opportunity.candidates(breakdown)
    assert row.due_date == due


def test_only_corrective_orders(soon, make_wo, improvement):
    assert codes(make_wo(wo_type=improvement)) == []


def test_accepting_adds_the_work_after_the_existing_tasks(soon, breakdown, manager_user):
    WorkOrderTask.objects.create(work_order=breakdown, sequence=1, description="Diagnostic")
    accepted = opportunity.accept(breakdown, soon, keep_anchor=True, user=manager_user)
    assert accepted.due_date == TODAY + timedelta(days=2)
    tasks = list(breakdown.tasks.order_by("sequence").values_list("sequence", "description"))
    assert tasks[0] == (1, "Diagnostic") and [row[0] for row in tasks] == [1, 2, 3]
    assert breakdown.parts.count() == 1
    assert codes(breakdown) == []


def test_the_plan_does_not_generate_the_same_due_date(soon, breakdown, manager_user):
    opportunity.accept(breakdown, soon, keep_anchor=True, user=manager_user)
    generation.generate_due(today=TODAY)
    assert not soon.work_orders.filter(pm_due_date=TODAY + timedelta(days=2)).exists()


def test_closing_with_the_anchor_kept(soon, breakdown, manager_user):
    due = soon.next_due_date
    opportunity.accept(breakdown, soon, keep_anchor=True, user=manager_user)
    opportunity.on_closed(breakdown, manager_user, S.COMPLETED)
    soon.refresh_from_db()
    assert soon.next_due_date == add_months(due, 1)
    assert PMOpportunity.objects.get().applied_at is not None


def test_closing_with_a_reset(soon, breakdown, manager_user):
    opportunity.accept(breakdown, soon, keep_anchor=False, user=manager_user)
    opportunity.on_closed(breakdown, manager_user, S.COMPLETED)
    soon.refresh_from_db()
    assert soon.triggers.get().anchor_date == TODAY
    assert soon.next_due_date == add_months(TODAY, 1)


def test_floating_plan_keeps_its_anchor(site, machine, gamme, prev, breakdown, manager_user):
    plan = make_plan(
        site,
        machine,
        gamme,
        prev,
        triggers=[
            {
                "trigger_type": "TIME",
                "interval_value": 1,
                "interval_unit": "MONTH",
                "anchor_date": TODAY + timedelta(days=1),
                "schedule_mode": "FLOATING",
            }
        ],
    )
    plans.set_opportunity(plan, days=3, meter=None)
    opportunity.accept(breakdown, plan, keep_anchor=True, user=manager_user)
    opportunity.on_closed(breakdown, manager_user, S.COMPLETED)
    plan.refresh_from_db()
    assert plan.last_completed_on == TODAY + timedelta(days=1)


def test_a_pending_preventive_order_is_cancelled(soon, breakdown, manager_user):
    pending = generation.create_order(soon, soon.next_due_date)
    opportunity.accept(breakdown, soon, keep_anchor=True, user=manager_user)
    opportunity.on_closed(breakdown, manager_user, S.COMPLETED)
    pending = WorkOrder.objects.get(pk=pending.pk)
    assert pending.base_state == S.CANCELLED
    assert breakdown.code in pending.status_history.order_by("-changed_at").first().comment


def test_cancelling_the_breakdown_releases_the_due_date(soon, breakdown, manager_user):
    opportunity.accept(breakdown, soon, keep_anchor=True, user=manager_user)
    opportunity.on_cancelled(breakdown, manager_user, S.APPROVED)
    assert not PMOpportunity.objects.exists()
    assert codes(breakdown) == ["PM-PRS"]


def test_the_api(api_client, soon, breakdown, technician_user, requester):
    url = f"/api/v1/work-orders/{breakdown.id}/opportunities/"
    api_client.force_authenticate(technician_user)
    body = api_client.get(url).json()
    assert [row["code"] for row in body["candidates"]] == ["PM-PRS"] and body["can_accept"]
    response = api_client.post(url, {"pm_plan": str(soon.id), "keep_anchor": True}, format="json")
    assert response.status_code == 201, response.json()
    body = api_client.get(url).json()
    assert body["candidates"] == [] and body["accepted"][0]["keep_anchor"] is True
    api_client.force_authenticate(requester)
    assert api_client.post(url, {"pm_plan": str(soon.id)}, format="json").status_code in (403, 404)
