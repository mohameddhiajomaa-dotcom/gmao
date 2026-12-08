"""Lot 24.3 (E79) : Mon espace (SPEC 9.11) — ses OT, son planning, ses heures, ses compétences,
habilitations, formations et EPI ; aucun coût ; compte sans fiche : vide."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.models import LookupValue
from apps.people.models import Skill
from apps.people.services import safety, skills
from apps.work.models import TimeEntry, WorkOrderAssignment

pytestmark = pytest.mark.django_db


def test_my_space(api_client, technician, technician_user, make_wo, trades, org, admin):
    work_order = make_wo(title="Fuite vérin")
    soon = timezone.now() + timedelta(days=2)
    WorkOrderAssignment.objects.create(
        work_order=work_order,
        trade=trades["MEC"],
        employee=technician,
        planned_hours=Decimal(3),
        scheduled_start=soon,
        scheduled_end=soon + timedelta(hours=3),
    )
    started = timezone.now() - timedelta(hours=3)
    TimeEntry.objects.create(
        work_order=work_order,
        employee=technician,
        started_at=started,
        ended_at=started + timedelta(hours=2),
        hours=Decimal(2),
        cost=Decimal(40),
        hourly_rate=Decimal(20),
    )
    skill = Skill.objects.create(
        organisation=org, trade=trades["MEC"], code="HYD", name="Hydraulique"
    )
    skills.set_level(technician, skill, 3)
    gloves = LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")
    safety.issue_ppe(technician, ppe_type=gloves, actor=admin, size="9")
    api_client.force_authenticate(technician_user)
    response = api_client.get("/api/v1/me/space/")
    assert response.status_code == 200, response.data
    data = response.data
    assert data["employee"]["full_name"] == "Amine Mansour"
    assert [row["code"] for row in data["work_orders"]] == [work_order.code]
    assert [row["code"] for row in data["assignments"]] == [work_order.code]
    assert data["week"]["hours"] in ("2.00", "0.00")
    assert data["skills"] == [{"skill_name": "Hydraulique", "level": 3}]
    assert [row["label"] for row in data["ppe"]] == ["Gants de protection"]
    text = str(data)
    assert "cost" not in text and "rate" not in text


def test_without_employee(api_client, make_member, site):
    api_client.force_authenticate(make_member("storekeeper", site))
    response = api_client.get("/api/v1/me/space/")
    assert response.status_code == 200 and response.data["employee"] is None
