"""Bloc 1.2 : historique des défaillances, Pareto par mode, taux de défaillances classées."""

from datetime import datetime

import pytest

from apps.analytics.services import failure_analysis
from apps.analytics.services.scope import Scope
from apps.analytics.tests.conftest import TZ, at
from apps.work.models import FailureCode, WorkOrder

pytestmark = pytest.mark.django_db


def scope(site, **extra):
    return Scope(
        site_ids=(site.pk,),
        start=datetime(2026, 1, 1, tzinfo=TZ),
        end=datetime(2027, 1, 1, tzinfo=TZ),
        tz=TZ,
        **extra,
    )


@pytest.fixture
def codes(org):
    leak = FailureCode.objects.get(organisation=org, code="MEC-FUI")
    vibration = FailureCode.objects.get(organisation=org, code="MEC-VIB")
    return leak, vibration


def coded(order, mode=None, *, to_classify=False, observed=""):
    WorkOrder.objects.filter(pk=order.pk).update(
        failure_problem=mode,
        failure_class=mode.parent if mode else order.failure_class,
        failure_to_classify=to_classify,
        failure_observed=observed,
    )
    order.refresh_from_db()
    return order


@pytest.fixture
def four(make_work_order, machine, component, codes):
    leak, vibration = codes
    coded(make_work_order(machine, downtime=(at(2026, 2, 1, 8), at(2026, 2, 1, 10))), leak)
    coded(make_work_order(component, downtime=(at(2026, 3, 1, 8), at(2026, 3, 1, 9))), leak)
    coded(make_work_order(machine, downtime=(at(2026, 4, 1, 8), at(2026, 4, 1, 12))), vibration)
    coded(
        make_work_order(machine, downtime=(at(2026, 5, 1, 8), at(2026, 5, 1, 9))),
        to_classify=True,
        observed="Dégagement d'huile",
    )


def test_pareto_by_mode_with_a_to_classify_bar(four, site):
    rows = failure_analysis.pareto(scope(site))
    assert [(row["code"], row["count"], row["downtime_hours"]) for row in rows] == [
        ("MEC-FUI", 2, 3.0),
        ("MEC-VIB", 1, 4.0),
        ("", 1, 1.0),
    ]
    assert rows[-1]["to_classify"] is True


def test_classified_rate(four, site):
    assert failure_analysis.classified_rate(scope(site)) == 75.0


def test_no_failure_means_no_rate(site):
    assert failure_analysis.classified_rate(scope(site)) is None


def test_machine_history_includes_open_orders_and_components(four, make_work_order, machine, site):
    make_work_order(machine, state="IN_PROGRESS", downtime=(at(2026, 6, 1, 8), None))
    rows = failure_analysis.history(scope(site, asset=machine))
    assert len(rows) == 5
    assert rows[0]["state"] == "IN_PROGRESS"
    assert "M1-C1" in {row["target_code"] for row in rows}  # composant rattaché à sa machine
    assert any(row["to_classify"] and row["observed"] == "Dégagement d'huile" for row in rows)
    assert len(failure_analysis.pareto(scope(site, asset=machine))) == 3


def test_failures_api(api_client, make_member, four, site, other_site):
    api_client.force_authenticate(make_member("maintenance_manager", site))
    response = api_client.get(
        "/api/v1/kpis/failures/", {"site": str(site.pk), "from": "2026-01-01", "to": "2026-12-31"}
    )
    assert response.status_code == 200, response.json()
    body = response.json()
    assert (body["classified_rate"], body["to_classify"], len(body["rows"])) == (75.0, 1, 4)
    assert body["pareto"][0]["code"] == "MEC-FUI"
    summary = api_client.get(
        "/api/v1/kpis/summary/", {"site": str(site.pk), "from": "2026-01-01", "to": "2026-12-31"}
    ).json()
    assert summary["reliability"]["classified_rate"] == 75.0
    assert api_client.get("/api/v1/kpis/failures/", {"site": str(other_site.pk)}).status_code in (
        400,
        403,
    )


def test_widget_lists_failures_to_classify(api_client, make_member, four, site):
    manager = make_member("maintenance_manager", site)
    api_client.force_authenticate(manager)
    body = api_client.get("/api/v1/dashboard/widgets/failures_to_classify/").json()
    assert body["total"] == 1
    assert body["items"][0]["detail"].startswith("Dégagement d'huile")
    codes = [row["code"] for row in api_client.get("/api/v1/dashboard/").json()["widgets"]]
    assert "failures_to_classify" in codes


def test_history_shows_the_reported_symptom(make_work_order, machine, site, org, codes):
    from apps.core.models import LookupValue

    leak, _vibration = codes
    order = coded(make_work_order(machine, downtime=(at(2026, 2, 1, 8), at(2026, 2, 1, 9))), leak)
    symptom = LookupValue.objects.get(organisation=org, domain="symptom", code="FUITE")
    WorkOrder.objects.filter(pk=order.pk).update(symptom=symptom)
    [row] = failure_analysis.history(scope(site))
    assert row["symptom"] == "Fuite"
