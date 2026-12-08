"""Bloc 2.1 (E56) : heures valorisées au taux individuel, coût standard en secours."""

from datetime import timedelta
from decimal import Decimal
from io import StringIO

import pytest
from django.core.management import call_command
from django.utils import timezone

from apps.people.models import RateBasis
from apps.people.services import rates
from apps.work.models import BaseState, TimeEntry, WorkOrder, WorkOrderAssignment
from apps.work.services import labor

pytestmark = pytest.mark.django_db
S = BaseState


@pytest.fixture
def started(make_wo, manager_user, move, technician):
    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


def hours(work_order, user, employee, amount, *, days_ago=0):
    return labor.add_time_entry(
        work_order,
        user=user,
        employee=employee,
        started_at=timezone.now() - timedelta(days=days_ago, hours=float(amount) + 1),
        hours=Decimal(amount),
    )


def individual(employee, cost, valid_from=None):
    return rates.add_employee_rate(
        employee,
        hourly_cost=Decimal(cost),
        valid_from=valid_from or timezone.localdate() - timedelta(days=400),
    )


def test_applicable_rate_prefers_the_individual_rate(technician, mec_rates):
    today = timezone.localdate()
    assert rates.applicable_rate(technician, today) == (Decimal("18.500"), RateBasis.STANDARD)
    individual(technician, "26.800")
    assert rates.applicable_rate(technician, today) == (Decimal("26.800"), RateBasis.INDIVIDUAL)


def test_applicable_rate_without_anything(technician):
    assert rates.applicable_rate(technician, timezone.localdate()) == (None, RateBasis.NONE)


def test_hours_are_valued_at_the_individual_rate(started, technician_user, technician, mec_rates):
    individual(technician, "26.800")
    entry = hours(started, technician_user, technician, "2")
    assert (entry.hourly_rate, entry.cost, entry.rate_basis) == (
        Decimal("26.800"),
        Decimal("53.600"),
        RateBasis.INDIVIDUAL,
    )


def test_without_individual_rate_the_standard_is_used_and_marked(
    started, technician_user, technician, mec_rates
):
    entry = hours(started, technician_user, technician, "2")
    assert (entry.cost, entry.rate_basis) == (Decimal("37.000"), RateBasis.STANDARD)


def test_without_any_rate_the_cost_is_incomplete(started, technician_user, technician):
    entry = hours(started, technician_user, technician, "2")
    started.refresh_from_db()
    assert (entry.cost, entry.rate_basis, started.labor_cost_incomplete) == (
        None,
        RateBasis.NONE,
        True,
    )


def test_a_rate_starting_yesterday_revalues_only_from_yesterday(
    started, technician_user, technician, mec_rates
):
    # Indépendant de l'heure du passage : « après » (il y a 1 h 30) tombe hier ou aujourd'hui.
    before = hours(started, technician_user, technician, "1", days_ago=3)
    after = labor.add_time_entry(
        started,
        user=technician_user,
        employee=technician,
        started_at=timezone.now() - timedelta(minutes=90),
        hours=Decimal("1"),
    )
    individual(technician, "26.800", valid_from=timezone.localdate() - timedelta(days=1))
    before.refresh_from_db()
    after.refresh_from_db()
    assert (before.rate_basis, before.cost) == (RateBasis.STANDARD, Decimal("18.500"))
    assert (after.rate_basis, after.cost) == (RateBasis.INDIVIDUAL, Decimal("26.800"))


def test_a_retroactive_rate_revalues_a_closed_order(
    started, technician_user, technician, mec_rates
):
    hours(started, technician_user, technician, "2")
    WorkOrder.objects.filter(pk=started.pk).update(base_state=S.CLOSED)
    individual(technician, "26.800")
    started.refresh_from_db()
    assert (started.labor_cost, started.total_cost) == (Decimal("53.600"), Decimal("53.600"))


def test_deleting_the_individual_rate_falls_back_to_the_standard(
    started, technician_user, technician, mec_rates
):
    rate = individual(technician, "26.800")
    entry = hours(started, technician_user, technician, "2")
    rates.delete_employee_rate(rate)
    entry.refresh_from_db()
    started.refresh_from_db()
    assert (entry.rate_basis, entry.cost, started.labor_cost) == (
        RateBasis.STANDARD,
        Decimal("37.000"),
        Decimal("37.000"),
    )


def test_a_new_standard_cost_changes_only_standard_lines(
    trades, started, manager_user, technician_user, technician, other_technician, mec_rates
):
    individual(technician, "26.800")
    mine = hours(started, technician_user, technician, "1")
    WorkOrderAssignment.objects.create(
        work_order=started, trade=trades["MEC"], employee=other_technician, planned_hours=1
    )
    theirs = hours(started, manager_user, other_technician, "1")
    rates.update_labor_rate(
        rates.rate_on(trades["MEC"], "TECHNICIAN", timezone.localdate()),
        hourly_cost=Decimal("20.000"),
    )
    mine.refresh_from_db()
    theirs.refresh_from_db()
    assert (mine.cost, theirs.cost) == (Decimal("26.800"), Decimal("20.000"))


def test_planned_cost_of_a_named_assignment_uses_the_individual_rate(
    make_wo, trades, technician, mec_rates
):
    individual(technician, "26.800")
    work_order = make_wo()
    named = WorkOrderAssignment(
        work_order=work_order, trade=trades["MEC"], employee=technician, planned_hours=Decimal("2")
    )
    anyone = WorkOrderAssignment(
        work_order=work_order, trade=trades["MEC"], planned_hours=Decimal("2")
    )
    assert (labor.planned_cost(named), labor.planned_cost(anyone)) == (
        Decimal("53.600"),
        Decimal("37.000"),
    )


def test_the_revalue_command_is_idempotent(started, technician_user, technician, mec_rates):
    hours(started, technician_user, technician, "2")
    TimeEntry.objects.update(hourly_rate=Decimal("1.000"), cost=Decimal("2.000"))
    first, second = StringIO(), StringIO()
    call_command("revalue_labor_costs", stdout=first)
    call_command("revalue_labor_costs", stdout=second)
    started.refresh_from_db()
    assert started.labor_cost == Decimal("37.000")
    assert "1 pointages revalorisés" in first.getvalue()
    assert "0 pointages revalorisés" in second.getvalue()
