"""Bloc 3.1 (E57) : sécurité de la machine, reprise dans chaque nouvel OT."""

import pytest

from apps.core.models import LookupValue
from apps.people.models import CertificationType
from apps.work.models import LotoPhase, WorkOrder
from apps.work.services import machine_safety, requests

pytestmark = pytest.mark.django_db


def url(asset):
    return f"/api/v1/assets/{asset.id}/safety/"


@pytest.fixture
def lists(org):
    def values(domain, *codes):
        return [LookupValue.objects.get(organisation=org, domain=domain, code=c) for c in codes]

    b1v = CertificationType.objects.create(
        organisation=org, code="B1V", name="Habilitation B1V", category="ELECTRICAL"
    )
    return {
        "hazards": values("hazard", "ECRASEMENT", "ELECTRIQUE"),
        "ppe": values("ppe", "GANTS", "LUNETTES"),
        "b1v": b1v,
    }


POINTS = [
    {"energy_type": "ELECTRICAL", "isolation_point": "Sectionneur Q1 armoire A12"},
    {"energy_type": "HYDRAULIC", "isolation_point": "Vanne V3 + purge accumulateur"},
    {"energy_type": "PNEUMATIC", "isolation_point": "Vanne générale 6 bar"},
]


def payload(lists, **extra):
    return {
        "hazard_ids": [row.id for row in lists["hazards"]],
        "hazard_notes": "Zone de pressage",
        "ppe_ids": [row.id for row in lists["ppe"]],
        "certification_ids": [lists["b1v"].id],
        "requires_permit": True,
        "permit_type": "ELECTRICAL",
        "isolation_points": POINTS,
        **extra,
    }


@pytest.fixture
def profiled(machine, lists, manager_user):
    return machine_safety.save_profile(
        machine,
        user=manager_user,
        hazards=lists["hazards"],
        hazard_notes="",
        ppe=lists["ppe"],
        certifications=[lists["b1v"]],
        requires_permit=True,
        permit_type="ELECTRICAL",
        points=POINTS,
    )


def test_hse_saves_and_a_technician_only_reads(
    api_client, make_member, machine, lists, technician_user
):
    api_client.force_authenticate(make_member("hse"))
    response = api_client.put(url(machine), payload(lists), format="json")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert [row["isolation_point"] for row in body["isolation_points"]] == [
        point["isolation_point"] for point in POINTS
    ]
    assert body["can_edit"] is True
    api_client.force_authenticate(technician_user)
    read = api_client.get(url(machine)).json()
    assert len(read["ppe"]) == 2 and read["can_edit"] is False
    assert api_client.put(url(machine), payload(lists), format="json").status_code == 403


def test_a_component_has_no_profile_of_its_own(api_client, manager_user, component, lists):
    api_client.force_authenticate(manager_user)
    assert api_client.put(url(component), payload(lists), format="json").status_code == 400


def test_values_from_another_domain_are_refused(api_client, manager_user, machine, lists):
    api_client.force_authenticate(manager_user)
    wrong = payload(lists, ppe_ids=[row.id for row in lists["hazards"]])
    response = api_client.put(url(machine), wrong, format="json")
    assert response.status_code == 400 and "ppe_ids" in response.json()["errors"]


def test_a_new_order_copies_the_machine_safety(profiled, make_wo, lists):
    work_order = make_wo()
    assert set(work_order.ppe.all()) == set(lists["ppe"])
    assert list(work_order.required_certifications.all()) == [lists["b1v"]]
    assert work_order.requires_permit and work_order.requires_loto
    assert work_order.safety_from_machine
    lock = work_order.loto_steps.filter(phase=LotoPhase.LOCK).order_by("sequence")
    unlock = work_order.loto_steps.filter(phase=LotoPhase.UNLOCK).order_by("sequence")
    names = [point["isolation_point"] for point in POINTS]
    assert [row.isolation_point for row in lock] == names
    assert [row.isolation_point for row in unlock] == names[::-1]
    assert [row.energy_type for row in lock] == ["ELECTRICAL", "HYDRAULIC", "PNEUMATIC"]


def test_an_order_on_a_component_copies_its_machine(profiled, make_wo, component):
    work_order = make_wo(asset=component)
    assert work_order.safety_from_machine and work_order.loto_steps.count() == 6


def test_a_converted_request_copies_too(profiled, requester, machine, manager_user):
    request = requests.create_request(user=requester, asset=machine, title="Fuite au vérin")
    work_order = requests.convert_request(request, user=manager_user)
    assert work_order.safety_from_machine and work_order.ppe.count() == 2


def test_without_profile_nothing_changes(make_wo):
    work_order = make_wo()
    assert not work_order.safety_from_machine
    assert (work_order.ppe.count(), work_order.loto_steps.count()) == (0, 0)
    assert not work_order.requires_loto


def test_a_later_change_keeps_existing_orders(profiled, make_wo, machine, manager_user):
    work_order = make_wo()
    machine_safety.save_profile(
        machine,
        user=manager_user,
        hazards=[],
        hazard_notes="",
        ppe=[],
        certifications=[],
        requires_permit=False,
        permit_type="",
        points=[],
    )
    work_order = WorkOrder.objects.get(pk=work_order.pk)
    assert work_order.ppe.count() == 2 and work_order.loto_steps.count() == 6


def test_an_empty_body_is_refused_and_keeps_the_profile(api_client, manager_user, profiled):
    api_client.force_authenticate(manager_user)
    response = api_client.put(url(profiled.asset), {}, format="json")
    assert response.status_code == 400
    assert profiled.isolation_points.count() == 3


def _plan_points(machine, user):
    """Plan d'usine calibré du site de la machine, avec un sectionneur et un extincteur."""
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    from apps.locations import floor_plans
    from apps.locations import services as locations
    from apps.locations.models import SafetyPoint

    building = locations.create_location(
        site=machine.site, code="BAT-Z", name="Bâtiment Z", location_type="BUILDING"
    )
    buffer = io.BytesIO()
    Image.new("RGB", (200, 100), "white").save(buffer, format="PNG")
    upload = SimpleUploadedFile("p.png", buffer.getvalue(), "image/png")
    plan = floor_plans.create_floor_plan(location=building, name="", upload=upload, user=user)
    plan = floor_plans.calibrate(plan, p1=[0, 0], p2=[100, 0], distance_m="10", user=user)
    isolator = SafetyPoint.objects.create(
        floor_plan=plan,
        code="Q1",
        label="Sectionneur",
        point_type="ELECTRICAL_ISOLATOR",
        x_m=1,
        y_m=1,
    )
    extinguisher = SafetyPoint.objects.create(
        floor_plan=plan,
        code="EXT",
        label="Extincteur",
        point_type="FIRE_EXTINGUISHER",
        x_m=2,
        y_m=1,
    )
    return isolator, extinguisher


def test_an_isolation_point_links_to_the_plan_and_reaches_the_order(
    api_client, manager_user, machine, lists, make_wo
):
    """Lot 19.1 (E72) : le point de consignation désigne le sectionneur du plan d'usine."""
    isolator, extinguisher = _plan_points(machine, manager_user)
    api_client.force_authenticate(manager_user)
    points = [dict(POINTS[0], safety_point=str(isolator.id))]
    response = api_client.put(url(machine), payload(lists, isolation_points=points), format="json")
    assert response.status_code == 200, response.json()
    row = response.json()["isolation_points"][0]
    assert (row["safety_point_code"], row["floor_plan"]) == ("Q1", str(isolator.floor_plan_id))
    order = make_wo()
    steps = list(order.loto_steps.order_by("phase", "sequence"))
    assert {step.safety_point_id for step in steps} == {isolator.id}
    points = [dict(POINTS[0], safety_point=str(extinguisher.id))]
    response = api_client.put(url(machine), payload(lists, isolation_points=points), format="json")
    assert response.status_code == 400
