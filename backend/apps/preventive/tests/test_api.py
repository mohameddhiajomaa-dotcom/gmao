"""API des gammes et des plans préventifs (lot 16.1)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.models import LookupValue

pytestmark = pytest.mark.django_db


def gamme_payload(trades, motor):
    return {
        "code": "GM-PRS",
        "name": "Visite presse",
        "requires_loto": True,
        "tasks": [
            {
                "description": "Contrôler l'huile",
                "duration_hours": "0.5",
                "trade": str(trades["MEC"].pk),
            },
            {
                "description": "Mesurer la pression",
                "duration_hours": "1",
                "result_type": "MEASURE",
                "expected_min": "180",
                "expected_max": "210",
            },
        ],
        "parts": [{"item": str(motor.pk), "quantity": "1"}],
        "skills": [],
    }


@pytest.fixture
def planner(make_member):
    return make_member("planner")


def test_job_plan_and_pm_plan_end_to_end(api_client, planner, trades, motor, site, machine, org):
    api_client.force_authenticate(planner)
    created = api_client.post("/api/v1/job-plans/", gamme_payload(trades, motor), format="json")
    assert created.status_code == 201, created.json()
    body = created.json()
    assert (body["estimated_hours"], len(body["tasks"]), body["status"]) == ("1.50", 2, "DRAFT")
    gamme = body["id"]
    assert api_client.post(f"/api/v1/job-plans/{gamme}/activate/").json()["status"] == "ACTIVE"
    prev = LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")
    anchor = (timezone.localdate() + timedelta(days=30)).isoformat()
    plan = api_client.post(
        "/api/v1/pm-plans/",
        {
            "site": str(site.pk),
            "code": "PM-PRS",
            "name": "Visite mensuelle",
            "job_plan": gamme,
            "asset": str(machine.pk),
            "wo_type": str(prev.pk),
            "triggers": [
                {
                    "trigger_type": "TIME",
                    "interval_value": 1,
                    "interval_unit": "MONTH",
                    "anchor_date": anchor,
                }
            ],
        },
        format="json",
    )
    assert plan.status_code == 201, plan.json()
    assert plan.json()["next_due_date"] == anchor
    generated = api_client.post(f"/api/v1/pm-plans/{plan.json()['id']}/generate/")
    assert generated.status_code == 201, generated.json()
    work_order = api_client.get(f"/api/v1/work-orders/{generated.json()['id']}/").json()
    assert (work_order["pm_plan_code"], work_order["base_state"]) == ("PM-PRS", "APPROVED")
    suspended = api_client.post(f"/api/v1/pm-plans/{plan.json()['id']}/suspend/")
    assert suspended.json()["status"] == "SUSPENDED"


def test_technician_reads_but_cannot_write(api_client, technician_user, trades, motor):
    api_client.force_authenticate(technician_user)
    assert api_client.get("/api/v1/job-plans/").status_code == 200
    assert api_client.get("/api/v1/pm-plans/").status_code == 200
    response = api_client.post("/api/v1/job-plans/", gamme_payload(trades, motor), format="json")
    assert response.status_code == 403


def test_invalid_plan_reports_triggers(api_client, planner, site, machine, org, trades, motor):
    api_client.force_authenticate(planner)
    gamme = api_client.post(
        "/api/v1/job-plans/", gamme_payload(trades, motor), format="json"
    ).json()
    api_client.post(f"/api/v1/job-plans/{gamme['id']}/activate/")
    prev = LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")
    response = api_client.post(
        "/api/v1/pm-plans/",
        {
            "site": str(site.pk),
            "code": "PM-X",
            "name": "X",
            "job_plan": gamme["id"],
            "asset": str(machine.pk),
            "wo_type": str(prev.pk),
            "triggers": [],
        },
        format="json",
    )
    assert response.status_code == 400
    assert "triggers" in response.json()["errors"]
