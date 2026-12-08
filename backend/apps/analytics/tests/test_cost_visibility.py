"""Bloc 2.1 (E56) : main-d'œuvre des indicateurs de coûts réservée, sur toute la portée."""

import pytest

pytestmark = pytest.mark.django_db
URL = "/api/v1/kpis/"


def costs_of(api_client, user, **params):
    api_client.force_authenticate(user)
    summary = api_client.get(f"{URL}summary/", params).json()
    by_month = api_client.get(f"{URL}costs-by-month/", params).json()
    return summary, by_month


def test_a_planner_sees_parts_but_not_labor(api_client, make_member, site):
    summary, by_month = costs_of(api_client, make_member("planner"))
    assert summary["costs"]["labor"] is None and summary["costs"]["total"] is None
    assert summary["costs"]["parts"] is not None
    assert summary["labor_cost_visible"] is False
    rows = by_month["results"] if isinstance(by_month, dict) else by_month
    assert all(row["labor"] is None and row["total"] is None for row in rows)


def test_the_manager_sees_labor(api_client, make_member, site):
    summary, _ = costs_of(api_client, make_member("maintenance_manager"))
    assert summary["costs"]["labor"] is not None and summary["labor_cost_visible"] is True


def test_a_manager_limited_to_one_site_on_a_two_site_scope(
    api_client, make_member, site, other_site
):
    from apps.core.tests.factories import grant

    user = make_member("planner")
    grant(user, "maintenance_manager", site=site)
    summary, _ = costs_of(api_client, user)
    assert summary["costs"]["labor"] is None
    summary, _ = costs_of(api_client, user, site=str(site.id))
    assert summary["costs"]["labor"] is not None


def test_the_month_costs_widget_hides_labor_from_a_planner(make_member, site):
    from apps.analytics.services.filters import WidgetFilters
    from apps.analytics.widgets import month_costs

    values = {
        row["key"]: row["value"]
        for row in month_costs(make_member("planner"), WidgetFilters())["values"]
    }
    assert (values["labor"], values["total"], values["total_previous"]) == (None, None, None)
    assert values["parts"] is not None
