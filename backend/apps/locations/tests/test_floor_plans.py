import io
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import SiteFactory
from apps.locations import floor_plans, services
from apps.locations.models import LocationType as T
from apps.locations.models import PlanStatus, PlanZone, SafetyPoint, ZoneType

pytestmark = pytest.mark.django_db


def png(width=400, height=200, name="plan.png") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return SimpleUploadedFile(name, buffer.getvalue(), "image/png")


def pdf_file(name="plan.pdf") -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (300, 150), "white").save(buffer, format="PDF")
    return SimpleUploadedFile(name, buffer.getvalue(), "application/pdf")


def svg(body='<rect width="10" height="10"/>', attrs='width="800" height="600"'):
    content = f'<svg xmlns="http://www.w3.org/2000/svg" {attrs}>{body}</svg>'
    return SimpleUploadedFile("plan.svg", content.encode(), "image/svg+xml")


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org)


@pytest.fixture
def building(site):
    return services.create_location(
        site=site, parent=None, code="BAT-A", name="Bâtiment A", location_type=T.BUILDING
    )


def make_plan(building, admin, upload=None):
    return floor_plans.create_floor_plan(
        location=building, name="", upload=upload or png(), user=admin
    )


def test_a_png_plan_is_ready_with_its_size(building, admin):
    plan = make_plan(building, admin)
    assert plan.site_id == building.site_id
    assert plan.name == "Bâtiment A"
    assert (plan.status, plan.width_px, plan.height_px) == (PlanStatus.READY, 400, 200)
    assert plan.image_document.kind == "FLOOR_PLAN"
    assert plan.image_document.mime_type == "image/png"
    assert not plan.is_calibrated


def test_a_plan_belongs_to_a_building_or_a_floor(site, building, admin):
    zone = services.create_location(
        site=site, parent=building, code="Z1", name="Z1", location_type=T.ZONE
    )
    with pytest.raises(ValidationError) as error:
        make_plan(zone, admin)
    assert "location" in error.value.message_dict


def test_one_plan_per_location(building, admin):
    make_plan(building, admin)
    with pytest.raises(BusinessRuleError):
        make_plan(building, admin)


def test_unsupported_files_are_refused(building, admin):
    text = SimpleUploadedFile("plan.txt", b"hello", "text/plain")
    with pytest.raises(ValidationError) as error:
        make_plan(building, admin, text)
    assert "PNG, JPG, WebP, SVG ou PDF" in error.value.message_dict["file"][0]


def test_a_clean_svg_is_accepted_with_its_size(building, admin):
    plan = make_plan(building, admin, svg())
    assert (plan.width_px, plan.height_px) == (800, 600)
    assert plan.image_document.mime_type == "image/svg+xml"


def test_the_svg_size_comes_from_the_viewbox(building, admin):
    plan = make_plan(building, admin, svg(attrs='viewBox="0 0 1200 500"'))
    assert (plan.width_px, plan.height_px) == (1200, 500)


@pytest.mark.parametrize(
    "body",
    [
        "<script>alert(1)</script>",
        '<rect onload="alert(1)" width="1" height="1"/>',
        "<foreignObject><div/></foreignObject>",
        '<a href="javascript:alert(1)"><rect/></a>',
        '<image href="https://evil.example/x.png"/>',
        '<style>@import "https://evil.example/x.css";</style>',
    ],
)
def test_active_or_external_svg_content_is_refused(building, admin, body):
    with pytest.raises(ValidationError) as error:
        make_plan(building, admin, svg(body))
    assert "élément interdit" in error.value.message_dict["file"][0]


def test_an_svg_with_entities_is_refused(building, admin):
    content = b'<!DOCTYPE svg [<!ENTITY a "x">]><svg width="1" height="1"/>'
    with pytest.raises(ValidationError):
        make_plan(building, admin, SimpleUploadedFile("p.svg", content, "image/svg+xml"))


def test_a_pdf_is_converted_after_commit(building, admin, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        plan = make_plan(building, admin, pdf_file())
    plan.refresh_from_db()
    assert plan.status == PlanStatus.READY
    assert plan.source_document.mime_type == "application/pdf"
    assert plan.image_document.mime_type == "image/png"
    # 300 × 150 points à 150 dpi (le PDF de Pillow est à 72 dpi).
    assert (plan.width_px, plan.height_px) == (625, 313)


def test_an_unreadable_pdf_fails_without_crashing(
    building, admin, django_capture_on_commit_callbacks
):
    broken = SimpleUploadedFile("p.pdf", b"%PDF-1.4\n garbage", "application/pdf")
    with django_capture_on_commit_callbacks(execute=True):
        plan = make_plan(building, admin, broken)
    plan.refresh_from_db()
    assert plan.status == PlanStatus.FAILED
    assert plan.status_message


def test_calibration_gives_metres_per_pixel(building, admin):
    plan = make_plan(building, admin)
    plan = floor_plans.calibrate(plan, p1=[0, 0], p2=[300, 0], distance_m="15", user=admin)
    assert plan.meters_per_pixel == Decimal("0.05")
    assert plan.width_m == Decimal("20") and plan.height_m == Decimal("10")
    assert plan.calibration == {"p1": [0.0, 0.0], "p2": [300.0, 0.0], "distance_m": "15"}


@pytest.mark.parametrize(
    ("p1", "p2", "distance", "field"),
    [
        ([0, 0], [5, 0], "1", "p2"),  # points trop proches
        ([0, 0], [100, 0], "0", "distance_m"),
        ([0, 0], [500, 0], "1", "p2"),  # hors de l'image
        ("x", [100, 0], "1", "p1"),
    ],
)
def test_bad_calibrations_are_refused(building, admin, p1, p2, distance, field):
    plan = make_plan(building, admin)
    with pytest.raises(ValidationError) as error:
        floor_plans.calibrate(plan, p1=p1, p2=p2, distance_m=distance, user=admin)
    assert field in error.value.message_dict


def test_a_new_version_keeps_the_calibration_when_the_size_is_the_same(building, admin):
    plan = make_plan(building, admin)
    floor_plans.calibrate(plan, p1=[0, 0], p2=[300, 0], distance_m="15", user=admin)
    plan = floor_plans.new_version(plan, upload=png(), user=admin)
    assert plan.version == 2 and plan.meters_per_pixel == Decimal("0.05")
    plan = floor_plans.new_version(plan, upload=png(800, 400), user=admin)
    assert plan.version == 3 and plan.meters_per_pixel is None and plan.calibration == {}


def calibrated(building, admin):
    plan = make_plan(building, admin)
    return floor_plans.calibrate(plan, p1=[0, 0], p2=[300, 0], distance_m="15", user=admin)


def test_a_zone_needs_three_points_on_the_plan(building, admin):
    plan = calibrated(building, admin)
    zone = PlanZone(floor_plan=plan, name="Atelier", zone_type=ZoneType.WORKSHOP)
    zone.polygon = [[0, 0], [5, 0]]
    with pytest.raises(ValidationError):
        floor_plans.save_zone(zone, user=admin)
    zone.polygon = [[0, 0], [5, 0], [25, 5]]  # 25 m > 20 m de large
    with pytest.raises(ValidationError):
        floor_plans.save_zone(zone, user=admin)
    zone.polygon = [[0, 0], [5, 0], [5, 5]]
    floor_plans.save_zone(zone, user=admin)
    assert zone.pk and zone.atex_zone == ""


def test_an_atex_zone_states_its_class(building, admin):
    plan = calibrated(building, admin)
    zone = PlanZone(
        floor_plan=plan, name="Peinture", zone_type=ZoneType.ATEX, polygon=[[0, 0], [5, 0], [5, 5]]
    )
    with pytest.raises(ValidationError) as error:
        floor_plans.save_zone(zone, user=admin)
    assert "atex_zone" in error.value.message_dict
    zone.atex_zone = "2"
    floor_plans.save_zone(zone, user=admin)


def test_nothing_is_placed_before_calibration(building, admin):
    plan = make_plan(building, admin)
    point = SafetyPoint(floor_plan=plan, code="q1", label="Sectionneur", point_type="VALVE")
    point.x_m, point.y_m = 1, 1
    with pytest.raises(BusinessRuleError):
        floor_plans.save_safety_point(point, user=admin)


def test_safety_point_codes_are_unique_on_a_plan(building, admin):
    plan = calibrated(building, admin)
    first = SafetyPoint(
        floor_plan=plan,
        code="q12",
        label="Sectionneur",
        point_type="ELECTRICAL_ISOLATOR",
        x_m=1,
        y_m=1,
    )
    floor_plans.save_safety_point(first, user=admin)
    assert first.code == "Q12"
    second = SafetyPoint(
        floor_plan=plan, code="Q12", label="Autre", point_type="VALVE", x_m=2, y_m=2
    )
    with pytest.raises(ValidationError):
        floor_plans.save_safety_point(second, user=admin)
