import io
from datetime import timedelta

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.assets.models import AssetPosition
from apps.assets.services import assets, positions
from apps.core.models import LookupValue
from apps.core.tests.factories import SiteFactory
from apps.inventory.models import Warehouse
from apps.locations import floor_plans
from apps.locations import services as locations
from apps.locations.models import SafetyPoint
from apps.work.services import machine_safety, orders

pytestmark = pytest.mark.django_db
PLANS = "/api/v1/floor-plans/"


def png(width=400, height=200, name="plan.png"):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), "image/png")


def link_isolation(machine, point, user):
    """Fiche sécurité de la machine : un point de consignation relié au point du plan."""
    machine_safety.save_profile(
        machine,
        user=user,
        hazards=[],
        hazard_notes="",
        ppe=[],
        certifications=[],
        requires_permit=False,
        permit_type="",
        points=[{"isolation_point": f"Sectionneur {point.code}", "safety_point": point.pk}],
    )


@pytest.fixture
def building(site):
    return locations.create_location(
        site=site, code="BAT-A", name="Bâtiment A", location_type="BUILDING"
    )


@pytest.fixture
def plan_line(site, building):
    return locations.create_location(
        site=site, parent=building, code="A-L1", name="Ligne 1", location_type="LINE"
    )


@pytest.fixture
def plan(building, admin):
    plan = floor_plans.create_floor_plan(location=building, name="RDC", upload=png(), user=admin)
    return floor_plans.calibrate(plan, p1=[0, 0], p2=[300, 0], distance_m="15", user=admin)


@pytest.fixture
def press_a(site, plan_line, press):
    return assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=plan_line,
        asset_class=press,
        code="PR-1",
        name="Presse 1",
        attributes={"force_t": 250},
        criticality="A",
    )


def test_a_manager_uploads_and_calibrates_a_plan(api_client, make_member, building):
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.post(
        PLANS, {"location": str(building.id), "file": png()}, format="multipart"
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["name"], body["status"], body["width_px"]) == ("Bâtiment A", "READY", 400)
    assert body["is_calibrated"] is False and body["image_mime_type"] == "image/png"
    response = api_client.post(
        f"{PLANS}{body['id']}/calibrate/",
        {"p1": [0, 0], "p2": [300, 0], "distance_m": "15"},
        format="json",
    )
    assert response.status_code == 200
    assert response.json()["width_m"] == "20.000"
    image = api_client.get(f"{PLANS}{body['id']}/image/")
    assert image.status_code == 200 and image["Content-Type"] == "image/png"


def test_an_svg_image_is_served_with_a_strict_policy(api_client, admin, building):
    svg = b'<svg xmlns="http://www.w3.org/2000/svg" width="100" height="50"/>'
    plan = floor_plans.create_floor_plan(
        location=building,
        name="",
        upload=SimpleUploadedFile("p.svg", svg, "image/svg+xml"),
        user=admin,
    )
    api_client.force_authenticate(admin)
    response = api_client.get(f"{PLANS}{plan.id}/image/")
    assert response["Content-Type"] == "image/svg+xml"
    assert "default-src 'none'" in response["Content-Security-Policy"]


def test_a_technician_reads_plans_but_cannot_change_them(api_client, make_member, plan, press_a):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(PLANS).json()["count"] == 1
    assert api_client.get(f"{PLANS}{plan.id}/layers/").status_code == 200
    response = api_client.put(
        f"/api/v1/assets/{press_a.id}/position/",
        {"floor_plan": str(plan.id), "x_m": 1, "y_m": 1},
        format="json",
    )
    assert response.status_code == 403
    response = api_client.post(
        f"{PLANS}{plan.id}/calibrate/",
        {"p1": [0, 0], "p2": [100, 0], "distance_m": "1"},
        format="json",
    )
    assert response.status_code == 403


def test_another_sites_plan_is_invisible(api_client, make_member, org, site, plan):
    other = SiteFactory(organisation=org, code="SOU")
    api_client.force_authenticate(make_member("maintenance_manager", site=other))
    assert api_client.get(PLANS).json()["count"] == 0
    assert api_client.get(f"{PLANS}{plan.id}/").status_code == 404


def test_placing_a_machine_through_the_api_is_historised(api_client, make_member, plan, press_a):
    user = make_member("planner")
    api_client.force_authenticate(user)
    url = f"/api/v1/assets/{press_a.id}/position/"
    response = api_client.put(
        url,
        {"floor_plan": str(plan.id), "x_m": "2.5", "y_m": 3, "rotation_deg": 90, "width_m": 2},
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["rotation_deg"] == 90
    api_client.put(url, {"floor_plan": str(plan.id), "x_m": 4, "y_m": 3}, format="json")
    history = api_client.get(f"/api/v1/assets/{press_a.id}/positions/").json()
    assert [row["x_m"] for row in history] == ["4.000", "2.500"]
    assert history[0]["moved_by"]["id"] == str(user.id)
    assert api_client.get(url).json()["x_m"] == "4.000"
    assert api_client.delete(url).status_code == 204
    assert api_client.get(url).status_code == 404


def test_placing_outside_the_plan_is_a_validation_error(api_client, admin, plan, press_a):
    api_client.force_authenticate(admin)
    response = api_client.put(
        f"/api/v1/assets/{press_a.id}/position/",
        {"floor_plan": str(plan.id), "x_m": 50, "y_m": 3},
        format="json",
    )
    assert response.status_code == 400
    assert "x_m" in response.json()["errors"]


def test_layers_list_placed_and_unplaced_machines(api_client, admin, site, plan, press_a, press):
    other = assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=press_a.location,
        asset_class=press,
        code="PR-2",
        name="Presse 2",
        attributes={"force_t": 100},
    )
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    point = SafetyPoint.objects.create(
        floor_plan=plan,
        code="Q1",
        label="Sectionneur",
        point_type="ELECTRICAL_ISOLATOR",
        x_m=1,
        y_m=1,
    )
    link_isolation(press_a, point, admin)
    warehouse = Warehouse.objects.create(site=site, code="MAG-A", name="Magasin A")
    positions.place_warehouse(warehouse, plan, x_m=8, y_m=2, user=admin)
    api_client.force_authenticate(admin)
    body = api_client.get(f"{PLANS}{plan.id}/layers/").json()
    assert [row["code"] for row in body["machines"]] == ["PR-1"]
    assert body["machines"][0]["family_name"] == "Presse"
    assert [row["code"] for row in body["unplaced"]] == [other.code]
    assert body["safety_points"][0]["machines"] == [
        {"id": str(press_a.id), "code": "PR-1", "name": "Presse 1"}
    ]
    assert [row["code"] for row in body["warehouses"]] == ["MAG-A"]


def test_live_counts_open_and_overdue_work_orders(api_client, admin, org, plan, press_a):
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    corrective = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    orders.create_work_order(user=admin, title="Fuite", wo_type=corrective, asset=press_a)
    late = orders.create_work_order(user=admin, title="Bruit", wo_type=corrective, asset=press_a)
    late.due_date = timezone.now() - timedelta(days=1)
    late.save()
    api_client.force_authenticate(admin)
    body = api_client.get(f"{PLANS}{plan.id}/live/").json()
    assert body["machines"] == [
        {
            "id": str(press_a.id),
            "status": "IN_SERVICE",
            "family": str(press_a.asset_class_id),
            "criticality": "A",
            "open_work_orders": 2,
            "overdue_work_orders": 1,
            # Santé (lot 28) : les deux OT sont des brouillons, hors backlog (choix 1) ; ni
            # point ni âge : pannes et backlog à 100.
            "health": {"score": 100, "band": "GOOD"},
        }
    ]
    assert api_client.get(f"{PLANS}{plan.id}/live/?criticality=B").json()["machines"] == []
    summary = api_client.get(f"/api/v1/assets/{press_a.id}/plan-summary/").json()
    assert summary["open_count"] == 2 and summary["position"]["x_m"] == "2.000"
    assert {row["overdue"] for row in summary["open_work_orders"]} == {True, False}


def test_live_health_is_for_monitoring_readers_only(
    api_client, admin, make_member, site, plan, press_a
):
    """Santé des machines du plan (lot 28.2) : lisible avec la surveillance du site (HSE), pas
    par le demandeur qui lit pourtant le plan ; machine en panne → plafonnée à 39."""
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    press_a.status = "BROKEN_DOWN"
    press_a.save(update_fields=["status"])
    api_client.force_authenticate(make_member("hse", site=site))
    machine = api_client.get(f"{PLANS}{plan.id}/live/").json()["machines"][0]
    assert machine["health"] == {"score": 39, "band": "CRITICAL"}
    api_client.force_authenticate(make_member("requester", site=site))
    response = api_client.get(f"{PLANS}{plan.id}/live/")
    assert response.status_code == 200
    assert response.json()["machines"][0]["health"] is None


def test_live_health_is_computed_in_one_batch(api_client, admin, site, plan, plan_line, press):
    """Le plan est rafraîchi toutes les 30 s : le nombre de requêtes ne dépend pas du nombre de
    machines placées."""
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    def place(code):
        machine = assets.create_asset(
            site=site,
            node_type="MACHINE",
            location=plan_line,
            asset_class=press,
            code=code,
            name=code,
            attributes={"force_t": 250},
        )
        positions.place(machine, plan, x_m=2, y_m=3, user=admin)

    api_client.force_authenticate(admin)
    place("PR-1")
    api_client.get(f"{PLANS}{plan.id}/live/")  # droits de l'utilisateur mis en cache
    with CaptureQueriesContext(connection) as one:
        assert api_client.get(f"{PLANS}{plan.id}/live/").json()["machines"][0]["health"]
    place("PR-2")
    place("PR-3")
    with CaptureQueriesContext(connection) as three:
        body = api_client.get(f"{PLANS}{plan.id}/live/").json()
    assert [row["health"]["score"] for row in body["machines"]] == [100, 100, 100]
    assert len(three) == len(one)


def test_safety_points_and_zones_through_the_api(api_client, admin, plan, press_a):
    api_client.force_authenticate(admin)
    response = api_client.post(
        "/api/v1/safety-points/",
        {
            "floor_plan": str(plan.id),
            "code": "q7",
            "label": "Sectionneur presse",
            "point_type": "ELECTRICAL_ISOLATOR",
            "energy_type": "ELECTRICAL",
            "x_m": 3,
            "y_m": 4,
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["code"] == "Q7"
    link_isolation(press_a, SafetyPoint.objects.get(pk=response.json()["id"]), admin)
    summary = api_client.get(f"/api/v1/assets/{press_a.id}/plan-summary/").json()
    assert [
        (row["isolation_point"], row["safety_point_code"], row["floor_plan"])
        for row in summary["isolation_points"]
    ] == [("Sectionneur Q7", "Q7", str(plan.id))]
    response = api_client.post(
        "/api/v1/plan-zones/",
        {
            "floor_plan": str(plan.id),
            "name": "Peinture",
            "zone_type": "ATEX",
            "atex_zone": "2",
            "polygon": [[0, 0], [5, 0], [5, 5]],
            "color": "#ff0000",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    zone_id = response.json()["id"]
    response = api_client.patch(
        f"/api/v1/plan-zones/{zone_id}/", {"zone_type": "WORKSHOP"}, format="json"
    )
    assert response.json()["atex_zone"] == ""
    assert api_client.delete(f"/api/v1/plan-zones/{zone_id}/").status_code == 204


def test_deleting_a_plan_closes_its_positions(api_client, admin, plan, press_a):
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{PLANS}{plan.id}/").status_code == 204
    assert not AssetPosition.objects.filter(asset=press_a, valid_to__isnull=True).exists()


def test_a_warehouse_is_placed_through_the_api(api_client, make_member, site, plan):
    warehouse = Warehouse.objects.create(site=site, code="MAG-A", name="Magasin A")
    api_client.force_authenticate(make_member("planner"))
    response = api_client.put(
        f"/api/v1/warehouses/{warehouse.id}/position/",
        {"floor_plan": str(plan.id), "x_m": 3, "y_m": 2},
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["x_m"] == "3.000"


def test_live_status_filter_is_about_machines_not_the_plan(api_client, admin, plan, press_a):
    """`?status=` filtre les machines ; le plan (dont l'état est « READY ») reste trouvé."""
    positions.place(press_a, plan, x_m=2, y_m=3, user=admin)
    api_client.force_authenticate(admin)
    response = api_client.get(f"{PLANS}{plan.id}/live/?status=BROKEN_DOWN")
    assert response.status_code == 200 and response.json()["machines"] == []
    response = api_client.get(f"{PLANS}{plan.id}/live/?status=IN_SERVICE&overdue=false")
    assert [row["id"] for row in response.json()["machines"]] == [str(press_a.id)]
