"""Lot 22.2 (E77) : Pareto par machine et par coût, MTBF par type de composant, top 10 enrichi."""

from decimal import Decimal

import pytest

from apps.analytics.services import failure_analysis, reliability
from apps.analytics.services.scope import Scope
from apps.assets.models import Asset
from apps.assets.services import assets, classes
from apps.work.models import WorkOrder

from .conftest import JANUARY, at

pytestmark = pytest.mark.django_db
D = Decimal


def january(*sites, **fields):
    return Scope(
        site_ids=tuple(site.pk for site in sites), start=JANUARY[0], end=JANUARY[1], **fields
    )


def _component(machine, kind, code):
    return assets.create_asset(
        site=machine.site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=kind,
        code=code,
        name=f"Composant {code}",
    )


def _failed(work_order, component):
    WorkOrder.objects.filter(pk=work_order.pk).update(failed_component=component)


@pytest.fixture
def second(make_machine):
    return make_machine("M2")


def test_pareto_by_machine_sorted_with_cumulative_percent(
    site, machine, component, second, make_work_order
):
    make_work_order(machine, downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 10)))
    make_work_order(component, downtime=(at(2026, 1, 12, 6), at(2026, 1, 12, 10)))
    make_work_order(second, downtime=(at(2026, 1, 20, 8), at(2026, 1, 20, 9)))
    rows = failure_analysis.pareto_by_machine(january(site))
    assert [(row["code"], row["count"]) for row in rows] == [("M1", 2), ("M2", 1)]
    assert rows[0]["downtime_hours"] == 6.0
    assert [row["cumulative_percent"] for row in rows] == [66.7, 100.0]


def test_pareto_by_cost_without_labor_excludes_labor(site, machine, second, make_work_order):
    make_work_order(machine, costs={"labor": "100", "parts": "50"}, started=at(2026, 1, 5, 8))
    make_work_order(second, costs={"parts": "120"}, started=at(2026, 1, 6, 8))
    make_work_order(
        machine, category="PREVENTIVE_TIME", costs={"parts": "999"}, started=at(2026, 1, 7, 8)
    )
    with_labor = failure_analysis.pareto_by_cost(january(site), with_labor=True)
    assert [(row["code"], row["cost"]) for row in with_labor] == [
        ("M1", D("150.000")),
        ("M2", D("120.000")),
    ]
    assert with_labor[0]["cumulative_percent"] == 55.6
    without = failure_analysis.pareto_by_cost(january(site), with_labor=False)
    assert [(row["code"], row["cost"]) for row in without] == [
        ("M2", D("120.000")),
        ("M1", D("50.000")),
    ]
    assert without[-1]["cumulative_percent"] == 100.0


def test_decommissioned_machine_left_out(site, machine, second, make_work_order):
    make_work_order(machine, started=at(2026, 1, 5, 8))
    make_work_order(second, started=at(2026, 1, 6, 8))
    Asset.objects.filter(pk=second.pk).update(status="DECOMMISSIONED")
    assert [row["code"] for row in failure_analysis.pareto_by_machine(january(site))] == ["M1"]


def test_mtbf_by_component_type(site, machine, component, second, component_type, make_work_order):
    other_motor = _component(second, component_type, "M2-C1")
    for target, failed, day in (
        (machine, component, 5),
        (component, component, 12),
        (second, other_motor, 20),
    ):
        work_order = make_work_order(target, downtime=(at(2026, 1, day, 8), at(2026, 1, day, 10)))
        _failed(work_order, failed)
    rows = reliability.by_component_type(january(site))
    (motors,) = [row for row in rows if row["code"] == "MOT"]
    assert (motors["components"], motors["failures"]) == (2, 3)
    assert motors["operating_hours"] == 594.0  # 296 h (M1) + 298 h (M2)
    assert motors["mtbf_hours"] == 198.0
    assert motors["mttr_hours"] == 2.0


def test_type_without_failure_has_no_mtbf(org, site, machine):
    drives = classes.create_class(
        organisation=org, kind="COMPONENT_TYPE", code="VAR", name="Variateur"
    )
    _component(machine, drives, "M1-V1")
    (row,) = [row for row in reliability.by_component_type(january(site)) if row["code"] == "VAR"]
    assert (row["components"], row["failures"], row["operating_hours"]) == (1, 0, 300.0)
    assert row["mtbf_hours"] is None and row["mttr_hours"] is None


def test_top_assets_sorted_by_cost_with_criticality_and_fmea(
    site, machine, component, second, make_work_order, admin
):
    from apps.reliability.services import fmeas

    Asset.objects.filter(pk=machine.pk).update(criticality="A")
    make_work_order(machine, costs={"labor": "40", "parts": "10"}, started=at(2026, 1, 5, 8))
    make_work_order(machine, costs={"parts": "10"}, started=at(2026, 1, 6, 8))
    make_work_order(second, costs={"parts": "300"}, started=at(2026, 1, 7, 8))
    fmea = fmeas.create(user=admin, title="Moteur", asset=component)
    fmeas.save_line(fmea, user=admin, severity=3, occurrence=3, detection=3)
    by_failures = reliability.top_assets(january(site))
    assert [row["code"] for row in by_failures] == ["M1", "M2"]
    first = by_failures[0]
    assert (first["criticality"], first["fmea_max_criticality"]) == ("A", 27)
    assert first["cost"] == D("60.000")
    by_cost = reliability.top_assets(january(site), by="cost", with_labor=False)
    assert [(row["code"], row["cost"]) for row in by_cost] == [
        ("M2", D("300.000")),
        ("M1", D("20.000")),
    ]


def test_api_routes_mask_labor_for_a_team_leader(
    api_client, site, machine, make_work_order, make_member, admin
):
    make_work_order(machine, costs={"labor": "100", "parts": "50"}, started=at(2026, 1, 5, 8))
    period = "from=2026-01-01&to=2026-01-30"
    api_client.force_authenticate(admin)
    full = api_client.get(f"/api/v1/kpis/failure-pareto/?by=cost&{period}")
    assert full.status_code == 200, full.data
    assert full.data["labor_included"] is True and full.data["rows"][0]["cost"] == "150.000"
    leader = make_member("team_leader", site)
    api_client.force_authenticate(leader)
    masked = api_client.get(f"/api/v1/kpis/failure-pareto/?by=cost&{period}")
    assert masked.data["labor_included"] is False and masked.data["rows"][0]["cost"] == "50.000"
    top = api_client.get(f"/api/v1/kpis/top-assets/?by=cost&{period}")
    assert top.data[0]["cost"] == "50.000"
    types = api_client.get(f"/api/v1/kpis/component-types/?{period}")
    assert types.status_code == 200
