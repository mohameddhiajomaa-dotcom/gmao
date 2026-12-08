"""Lot 24.2 (E79) : indicateurs d'équipe et individuels (SPEC 9.10)."""

from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.analytics.team_indicators import individual_indicators, team_indicators
from apps.core.models import LookupValue
from apps.work.models import TimeEntry, WorkOrder, WorkOrderAssignment

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


def last_monday():
    today = timezone.localdate()
    return today - timedelta(days=today.weekday() + 7)


def pointing(work_order, person, day, hours):
    start = datetime.combine(day, time(8), tzinfo=TUNIS)
    TimeEntry.objects.create(
        work_order=work_order,
        employee=person,
        started_at=start,
        ended_at=start + timedelta(hours=hours),
        hours=Decimal(hours),
    )


@pytest.fixture
def week_of_work(org, make_wo, technician, team, trades, day_shifts):
    monday = last_monday()
    preventive = LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")
    corrective_wo = make_wo(team=team, estimated_hours=Decimal(8))
    preventive_wo = make_wo(team=team, wo_type=preventive, title="Graissage")
    pointing(corrective_wo, technician, monday, 6)
    pointing(corrective_wo, technician, monday + timedelta(days=1), 4)
    pointing(preventive_wo, technician, monday + timedelta(days=2), 10)
    WorkOrder.objects.filter(pk=corrective_wo.pk).update(
        base_state="CLOSED",
        actual_end=datetime.combine(monday + timedelta(days=1), time(12), tzinfo=TUNIS),
    )
    WorkOrderAssignment.objects.create(
        work_order=corrective_wo, trade=trades["MEC"], employee=technician, planned_hours=Decimal(8)
    )
    return monday


def test_team_indicators(manager_user, site, team, week_of_work):
    monday = week_of_work
    rows = team_indicators(
        manager_user, site_id=site.pk, start=monday, end=monday + timedelta(days=6)
    )
    row = next(row for row in rows if row["team"] == team.pk)
    # Deux personnes de l'équipe (chef + technicien) × 5 jours × 8 h = 80 h de poste.
    assert (row["capacity_hours"], row["wo_hours"]) == (Decimal("80.00"), Decimal("20.00"))
    assert row["occupancy"] == Decimal("0.250")
    assert (row["preventive_share"], row["corrective_share"]) == (
        Decimal("0.500"),
        Decimal("0.500"),
    )
    assert (row["planned_hours"], row["actual_hours"]) == (Decimal("8.00"), Decimal("10.00"))
    assert row["actual_vs_planned"] == Decimal("1.250")


def test_individual_indicators(technician, week_of_work):
    monday = week_of_work
    data = individual_indicators(technician, start=monday, end=monday + timedelta(days=6))
    assert (data["capacity_hours"], data["wo_hours"]) == (Decimal("40.00"), Decimal("20.00"))
    assert data["occupancy"] == Decimal("0.500")
    assert (data["planned_hours"], data["actual_hours"]) == (Decimal("8.00"), Decimal("10.00"))


def test_api_rights(
    api_client, manager_user, team_leader_user, make_member, technician, site, week_of_work
):
    monday = week_of_work
    query = f"from={monday}&to={monday + timedelta(days=6)}"
    api_client.force_authenticate(manager_user)
    assert api_client.get(f"/api/v1/team-indicators/?site={site.pk}&{query}").status_code == 200
    individual = api_client.get(f"/api/v1/employees/{technician.pk}/indicators/?{query}")
    assert individual.status_code == 200 and individual.data["wo_hours"] == "20.00"
    api_client.force_authenticate(team_leader_user)
    rows = api_client.get(f"/api/v1/team-indicators/?site={site.pk}&{query}").data
    assert [row["name"] for row in rows] == ["Mécanique"]
    assert (
        api_client.get(f"/api/v1/employees/{technician.pk}/indicators/?{query}").status_code == 403
    )
    direction = make_member("management")
    api_client.force_authenticate(direction)
    assert api_client.get(f"/api/v1/team-indicators/?site={site.pk}&{query}").status_code == 200
    assert (
        api_client.get(f"/api/v1/employees/{technician.pk}/indicators/?{query}").status_code == 403
    )
    api_client.force_authenticate(make_member("technician", site))
    assert api_client.get(f"/api/v1/team-indicators/?site={site.pk}&{query}").status_code == 403
