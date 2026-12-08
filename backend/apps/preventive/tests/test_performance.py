"""Plans préventifs et prévisionnel : requêtes indépendantes du nombre de plans (audit)."""

from datetime import date

import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext

from apps.preventive.services import generation
from apps.preventive.tests.conftest import make_plan

pytestmark = pytest.mark.django_db


def count(api_client, url):
    with CaptureQueriesContext(connection) as context:
        response = api_client.get(url)
    assert response.status_code == 200, response.json()
    return len(context.captured_queries)


def plans(site, machine, gamme, prev, numbers):
    for number in numbers:
        plan = make_plan(site, machine, gamme, prev, anchor=date(2026, 1, 10), code=f"PM-{number}")
        generation.create_order(plan, date(2026, 1, 10))


def test_audit_130_132_lists_do_not_grow_with_plans(
    api_client, make_member, site, machine, gamme, prev
):
    api_client.force_authenticate(make_member("planner"))
    plans(site, machine, gamme, prev, range(2))
    few = (
        count(api_client, "/api/v1/pm-plans/?page_size=100"),
        count(api_client, "/api/v1/pm-plans/forecast/?start=2026-01-01"),
    )
    plans(site, machine, gamme, prev, range(2, 10))
    many = (
        count(api_client, "/api/v1/pm-plans/?page_size=100"),
        count(api_client, "/api/v1/pm-plans/forecast/?start=2026-01-01"),
    )
    assert many[0] - few[0] <= 2, (few, many)
    assert many[1] - few[1] <= 2, (few, many)
