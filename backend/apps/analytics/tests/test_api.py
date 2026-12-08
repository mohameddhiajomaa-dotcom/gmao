from datetime import timedelta
from uuid import uuid4

import pytest
from django.utils import timezone

pytestmark = pytest.mark.django_db
URL = "/api/v1/kpis/"


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


@pytest.fixture
def recent():
    now = timezone.now()
    return lambda days, hours=1: (
        now - timedelta(days=days),
        now - timedelta(days=days) + timedelta(hours=hours),
    )


def get(api_client, user, path, **params):
    api_client.force_authenticate(user)
    return api_client.get(URL + path, params)


def test_manager_reads_summary(api_client, manager, site, machine, make_work_order, recent):
    make_work_order(machine, downtime=recent(10, 2), costs={"labor": "80"})
    response = get(api_client, manager, "summary/", site=str(site.pk))
    assert response.status_code == 200, response.data
    body = response.json()
    assert set(body) == {
        "period",
        "reliability",
        "costs",
        "replacement_ratio",
        "labor_cost_visible",
    }
    assert body["reliability"]["failures"] == 1
    assert body["reliability"]["mttr_hours"] == 2.0
    assert body["costs"]["total"] == "80.000"
    assert body["replacement_ratio"] is None


def test_default_period_is_twelve_months(api_client, manager, site, machine):
    body = get(api_client, manager, "summary/").json()
    today = timezone.localdate()
    first = today.replace(day=1)
    for _month in range(11):
        first = (first - timedelta(days=1)).replace(day=1)
    assert body["period"] == {"from": first.isoformat(), "to": today.isoformat()}


def test_requester_forbidden(api_client, make_member, site):
    assert get(api_client, make_member("requester", site), "summary/").status_code == 403


def test_site_not_readable(api_client, make_member, site, other_site):
    technician = make_member("technician", site)
    response = get(api_client, technician, "summary/", site=str(other_site.pk))
    assert response.status_code == 400
    assert "site" in response.json()["errors"]


def test_unknown_asset(api_client, manager, site):
    response = get(api_client, manager, "summary/", asset=str(uuid4()))
    assert response.status_code == 400
    assert "asset" in response.json()["errors"]


def test_location_and_asset_together(api_client, manager, line, machine):
    response = get(api_client, manager, "summary/", asset=str(machine.pk), location=str(line.pk))
    assert response.status_code == 400
    assert "asset" in response.json()["errors"]


def test_end_before_start(api_client, manager):
    response = get(api_client, manager, "summary/", **{"from": "2026-03-01", "to": "2026-02-01"})
    assert response.status_code == 400
    assert "to" in response.json()["errors"]


def test_period_longer_than_36_months(api_client, manager):
    response = get(api_client, manager, "summary/", **{"from": "2022-01-01", "to": "2025-06-30"})
    assert response.status_code == 400
    assert "from" in response.json()["errors"]


def test_costs_by_month(api_client, manager, site):
    response = get(
        api_client, manager, "costs-by-month/", **{"from": "2026-01-01", "to": "2026-03-31"}
    )
    assert response.status_code == 200
    assert [row["month"] for row in response.json()] == ["2026-01-01", "2026-02-01", "2026-03-01"]


def test_top_assets_limit(api_client, manager, machine, make_machine, make_work_order, recent):
    for code in ("M2", "M3"):
        make_work_order(make_machine(code), downtime=recent(5))
    make_work_order(machine, downtime=recent(6))
    rows = get(api_client, manager, "top-assets/", limit="2").json()
    assert len(rows) == 2


def test_cost_breakdown_by_machine(api_client, manager, machine, make_work_order, recent):
    make_work_order(machine, downtime=recent(5), costs={"parts": "40"})
    rows = get(api_client, manager, "cost-breakdown/", by="machine").json()
    assert [(row["code"], row["total"]) for row in rows] == [("M1", "40.000")]


def test_replacement_ratio_for_a_machine_only(
    api_client, manager, line, machine, make_work_order, recent
):
    make_work_order(machine, downtime=recent(5), costs={"labor": "300"})
    assert (
        get(api_client, manager, "summary/", asset=str(machine.pk)).json()["replacement_ratio"]
        == 0.1
    )
    assert (
        get(api_client, manager, "summary/", location=str(line.pk)).json()["replacement_ratio"]
        is None
    )


def test_audit_60_thirty_seven_calendar_months_are_refused(api_client, manager, site):
    too_long = get(api_client, manager, "summary/", **{"from": "2023-01-01", "to": "2026-01-31"})
    assert too_long.status_code == 400
    allowed = get(api_client, manager, "summary/", **{"from": "2023-02-01", "to": "2026-01-31"})
    assert allowed.status_code == 200
