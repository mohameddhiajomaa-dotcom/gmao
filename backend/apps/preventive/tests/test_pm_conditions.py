"""Filtre sur mesure, tri et synthèse des plans préventifs (bloc 5.1, E64)."""

import json
from datetime import timedelta

import pytest

from apps.preventive.models import PMPlan

from .conftest import TODAY, make_plan

pytestmark = pytest.mark.django_db
URL = "/api/v1/pm-plans/"


@pytest.fixture
def three(site, machine, gamme, prev):
    late = make_plan(site, machine, gamme, prev, code="PM-LATE")
    soon = make_plan(site, machine, gamme, prev, code="PM-SOON")
    none = make_plan(site, machine, gamme, prev, code="PM-NONE")
    PMPlan.objects.filter(pk=late.pk).update(next_due_date=TODAY - timedelta(days=3))
    PMPlan.objects.filter(pk=soon.pk).update(next_due_date=TODAY + timedelta(days=4))
    PMPlan.objects.filter(pk=none.pk).update(next_due_date=None)
    return late, soon, none


def codes(response):
    assert response.status_code == 200, response.content
    return [row["code"] for row in response.json()["results"]]


def test_due_overdue_rule(api_client, admin, three, site):
    api_client.force_authenticate(admin)
    tree = {"op": "and", "rules": [{"field": "due", "operator": "in", "value": ["overdue"]}]}
    response = api_client.get(URL, {"where": json.dumps(tree), "site": str(site.pk)})
    assert codes(response) == ["PM-LATE"]
    tree["rules"][0]["value"] = ["week"]
    response = api_client.get(URL, {"where": json.dumps(tree), "site": str(site.pk)})
    assert codes(response) == ["PM-SOON"]


def test_ordering_by_next_due_puts_plans_without_due_last(api_client, admin, three, site):
    api_client.force_authenticate(admin)
    response = api_client.get(URL, {"ordering": "next_due_date", "site": str(site.pk)})
    assert codes(response) == ["PM-LATE", "PM-SOON", "PM-NONE"]


def test_summary(api_client, admin, three, site):
    late, _soon, _none = three
    PMPlan.objects.filter(pk=late.pk).update(status="SUSPENDED")
    api_client.force_authenticate(admin)
    response = api_client.get(URL + "summary/", {"site": str(site.pk)})
    assert response.status_code == 200, response.content
    assert response.json() == {"overdue": 0, "week": 1, "month": 1, "suspended": 1}


def test_schema_fields(api_client, admin):
    api_client.force_authenticate(admin)
    response = api_client.get("/api/v1/filters/pm_plans/schema/")
    assert response.status_code == 200
    keys = {row["key"] for row in response.json()["fields"]}
    assert {"asset", "job_plan", "status", "trigger_type", "due", "next_due_date"} <= keys
