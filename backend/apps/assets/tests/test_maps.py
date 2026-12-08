"""Lot 25.3 (E80) : carte des sites (SPEC 4.2) et carte de chaleur par zone (SPEC 4.3)."""

from datetime import timedelta
from decimal import Decimal
from itertools import count

import pytest
from django.utils import timezone

from apps.assets.models import Asset, AssetPosition
from apps.core.models import LookupValue, Site
from apps.core.tests.factories import SiteFactory
from apps.locations.models import PlanZone
from apps.work.models import FailureCode, WorkOrder, WorkOrderStatus

from .test_floor_plans_api import building, plan, plan_line, png, press_a  # noqa: F401

pytestmark = pytest.mark.django_db
_codes = count(1)


def order(org, asset, state, *, failure=False, labor=0, parts=0, days=5):
    start = timezone.now() - timedelta(days=days)
    return WorkOrder.objects.create(
        organisation=org,
        site=asset.site,
        code=f"OT-M-{next(_codes)}",
        title="Essai",
        wo_type=LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR"),
        status=WorkOrderStatus.objects.get(organisation=org, base_state=state),
        base_state=state,
        asset=asset,
        actual_start=start,
        actual_end=start + timedelta(hours=2) if state == "CLOSED" else None,
        production_stopped=failure,
        downtime_start=start if failure else None,
        downtime_end=start + timedelta(hours=2) if failure else None,
        failure_class=FailureCode.objects.filter(organisation=org, level="CLASS").first()
        if failure
        else None,
        labor_cost=Decimal(labor),
        parts_cost=Decimal(parts),
        service_cost=Decimal(0),
        total_cost=Decimal(labor + parts),
    )


def test_sites_map(api_client, make_member, org, site, press_a):  # noqa: F811
    Site.objects.filter(pk=site.pk).update(
        latitude=Decimal("34.7406"), longitude=Decimal("10.7603")
    )
    SiteFactory(organisation=org, code="SOU")
    Asset.objects.filter(pk=press_a.pk).update(status="BROKEN_DOWN")
    order(org, press_a, "APPROVED")
    order(org, press_a, "CLOSED")
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.get("/api/v1/sites/map/")
    assert response.status_code == 200, response.data
    rows = {row["code"]: row for row in response.data}
    sfx = rows["SFX"]
    assert (sfx["latitude"], sfx["longitude"]) == ("34.740600", "10.760300")
    assert (sfx["machines"], sfx["machines_down"], sfx["open_work_orders"]) == (1, 1, 1)
    assert "availability" in sfx and rows["SOU"]["latitude"] is None
    api_client.force_authenticate(make_member("technician", site))
    assert [row["code"] for row in api_client.get("/api/v1/sites/map/").data] == ["SFX"]


def test_heatmap_by_zone(api_client, make_member, org, site, plan, press_a):  # noqa: F811
    AssetPosition.objects.create(asset=press_a, floor_plan=plan, x_m=Decimal(5), y_m=Decimal(5))
    hot = PlanZone.objects.create(
        floor_plan=plan,
        name="Presses",
        zone_type="WORKSHOP",
        polygon=[[0, 0], [10, 0], [10, 10], [0, 10]],
    )
    cold = PlanZone.objects.create(
        floor_plan=plan,
        name="Stockage",
        zone_type="STORAGE",
        polygon=[[10, 0], [20, 0], [20, 10], [10, 10]],
    )
    PlanZone.objects.create(floor_plan=plan, name="Trait", zone_type="OTHER", polygon=[[0, 0]])
    for _index in range(2):
        order(org, press_a, "CLOSED", failure=True, labor=100, parts=50)
    url = f"/api/v1/floor-plans/{plan.pk}/heatmap/"
    api_client.force_authenticate(make_member("maintenance_manager"))
    failures = api_client.get(url, {"metric": "failures"})
    assert failures.status_code == 200, failures.data
    zones = {row["zone"]: row for row in failures.data["zones"]}
    assert (zones[str(hot.pk)]["value"], zones[str(hot.pk)]["intensity"]) == ("2.000", "1.000")
    assert (zones[str(cold.pk)]["value"], zones[str(cold.pk)]["intensity"]) == ("0.000", "0.000")
    assert zones[str(hot.pk)]["machines"] == 1
    costs = api_client.get(url, {"metric": "costs"}).data
    assert {row["zone"]: row["value"] for row in costs["zones"]}[str(hot.pk)] == "300.000"
    assert costs["labor_included"] is True
    api_client.force_authenticate(make_member("technician", site))
    masked = api_client.get(url, {"metric": "costs"}).data
    assert {row["zone"]: row["value"] for row in masked["zones"]}[str(hot.pk)] == "100.000"
    assert masked["labor_included"] is False
    assert api_client.get(url, {"metric": "temperature"}).status_code == 400
    api_client.force_authenticate(
        make_member("technician", SiteFactory(organisation=org, code="X"))
    )
    assert api_client.get(url, {"metric": "failures"}).status_code == 404
