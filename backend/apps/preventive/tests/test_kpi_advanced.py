"""Lot 25.1 (E80) : KPI avancés selon 02 § 18 — part du préventif, réalisation des PM, backlog
en semaines, ponctualité des fournisseurs."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.analytics.services import advanced
from apps.analytics.services.scope import Scope
from apps.work.models import TimeEntry, WorkOrder, WorkOrderAssignment

from .conftest import make_plan

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


def at(day, hour=12):
    return datetime.combine(day, time(hour), tzinfo=TUNIS)


def pointing(work_order, person, day, hours):
    TimeEntry.objects.create(
        work_order=work_order,
        employee=person,
        started_at=at(day, 8),
        ended_at=at(day, 8) + timedelta(hours=hours),
        hours=Decimal(hours),
    )


def scope_of(site, start, end):
    return Scope(site_ids=(site.pk,), start=at(start, 0), end=at(end, 0), tz=TUNIS)


def test_preventive_share_ignores_other_types(make_wo, technician, prev, improvement):
    day = timezone.localdate() - timedelta(days=3)
    pointing(make_wo(wo_type=prev, title="Graissage"), technician, day, 10)
    pointing(make_wo(), technician, day, 6)
    pointing(make_wo(wo_type=improvement, title="Carter"), technician, day, 4)
    split = advanced.preventive_split(TimeEntry.objects.all())
    assert (split["preventive_hours"], split["corrective_hours"]) == (
        Decimal("10.00"),
        Decimal("6.00"),
    )
    assert split["preventive_share"] == Decimal("0.625")


def test_pm_completion_with_tolerance_and_due_week(site, machine, gamme, prev, make_wo):
    plan = make_plan(site, machine, gamme, prev)
    today = timezone.localdate()
    monday = today - timedelta(days=today.weekday() + 35)
    cases = [  # échéance, fin réelle (None : pas faite), état
        (monday + timedelta(days=2), monday + timedelta(days=4), "CLOSED"),  # mercredi → vendredi
        (monday + timedelta(days=7), monday + timedelta(days=12), "CLOSED"),  # lundi → samedi
        (monday + timedelta(days=18), monday + timedelta(days=24), "CLOSED"),  # vendredi → jeudi
        (monday + timedelta(days=21), None, "APPROVED"),  # échue, pas faite
        (monday + timedelta(days=22), None, "CANCELLED"),  # annulée : hors calcul
        (today - timedelta(days=1), None, "APPROVED"),  # pas faite, encore dans son délai
    ]
    for due, done, state in cases:
        order = make_wo(wo_type=prev, title=f"PM {due}")
        WorkOrder.objects.filter(pk=order.pk).update(
            pm_plan=plan,
            pm_due_date=due,
            base_state=state,
            actual_end=at(done) if done else None,
        )
    result = advanced.pm_completion(scope_of(site, monday, today))
    assert (result["due"], result["on_time"]) == (4, 2)
    assert result["rate"] == Decimal("0.500")


def test_backlog_in_weeks(
    make_wo, move, manager_user, technician, leader, day_shifts, site, trades
):
    approved = make_wo(estimated_hours=Decimal(30))
    move(approved, manager_user, "APPROVED")
    pointing(approved, technician, timezone.localdate() - timedelta(days=1), 6)
    planned = make_wo(estimated_hours=Decimal(16), title="Révision pompe")
    move(planned, manager_user, "APPROVED", "PLANNED")
    done = make_wo(estimated_hours=Decimal(50), title="Terminé")
    WorkOrder.objects.filter(pk=done.pk).update(base_state="COMPLETED")
    # Avec des affectations, les heures prévues des affectations font foi (comme le planning).
    assigned = make_wo(estimated_hours=Decimal(50), title="Affecté")
    move(assigned, manager_user, "APPROVED")
    WorkOrderAssignment.objects.create(
        work_order=assigned, trade=trades["MEC"], planned_hours=Decimal(5)
    )
    unknown = make_wo(title="Sans estimation")
    move(unknown, manager_user, "APPROVED")
    result = advanced.backlog_weeks([site.pk], today=timezone.localdate())
    assert result["remaining_hours"] == Decimal("45.00")
    assert result["weekly_capacity"] == Decimal("80.00")
    assert result["weeks"] == Decimal("0.56")
    assert result["without_estimate"] == 1


def test_advanced_endpoint(api_client, manager_user, site):
    api_client.force_authenticate(manager_user)
    response = api_client.get(f"/api/v1/kpis/advanced/?site={site.pk}")
    assert response.status_code == 200, response.data
    assert set(response.data) == {"preventive", "pm", "backlog", "suppliers"}
    assert response.data["suppliers"]["on_time_rate"] is None
