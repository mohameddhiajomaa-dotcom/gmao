"""API du paramétrage machine (lot 18)."""

from decimal import Decimal

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from apps.assets.models import MachineParameter, Product

pytestmark = pytest.mark.django_db
URL = "/api/v1/"


@pytest.fixture
def technician(make_member, site):
    return make_member("technician", site)


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


def create(api_client, user, machine, **extra):
    api_client.force_authenticate(user)
    body = {
        "asset": str(machine.pk),
        "code": "PRESS",
        "name": "Pression hydraulique",
        "category": "PROCESS",
        "nominal_value": "180",
        "min_value": "175",
        "max_value": "185",
        "is_critical": True,
        **extra,
    }
    return api_client.post(URL + "machine-parameters/", body, format="json")


def test_create_and_values_only_by_request(api_client, manager, technician, machine):
    assert create(api_client, technician, machine).status_code == 403
    response = create(api_client, manager, machine)
    assert response.status_code == 201, response.content
    pk = response.json()["id"]
    bad = create(api_client, manager, machine, code="X", min_value="190")
    assert bad.status_code == 400
    # Modifier la fiche ne touche pas la valeur.
    api_client.patch(f"{URL}machine-parameters/{pk}/", {"nominal_value": "200"}, format="json")
    assert MachineParameter.objects.get(pk=pk).nominal_value == Decimal(180)
    api_client.force_authenticate(technician)
    asked = api_client.post(
        f"{URL}machine-parameters/{pk}/change-request/",
        {"field": "NOMINAL", "new_value": "182", "reason": "Usure des joints"},
        format="json",
    )
    assert asked.status_code == 201, asked.content
    assert asked.json()["status"] == "PENDING_APPROVAL"
    assert asked.json()["can_decide"] is False
    api_client.force_authenticate(manager)
    pending = api_client.get(URL + "parameter-changes/", {"status": "PENDING_APPROVAL"}).json()
    assert pending["count"] == 1 and pending["results"][0]["can_decide"] is True
    change = pending["results"][0]["id"]
    approved = api_client.post(f"{URL}parameter-changes/{change}/approve/", {}, format="json")
    assert approved.status_code == 200, approved.content
    assert MachineParameter.objects.get(pk=pk).nominal_value == Decimal(182)
    history = api_client.get(f"{URL}machine-parameters/{pk}/history/").json()
    assert history[0]["decided_by_name"]


def test_recipes_and_readings(api_client, manager, technician, machine, org):
    pk = create(api_client, manager, machine, is_critical=False).json()["id"]
    product = Product.objects.create(organisation=org, code="P-1", name="Produit 1")
    recipe = api_client.post(
        URL + "recipes/", {"asset": str(machine.pk), "product": str(product.pk)}, format="json"
    ).json()
    values = {
        "values": [
            {"parameter": pk, "nominal_value": "170", "min_value": "168", "max_value": "172"}
        ]
    }
    assert (
        api_client.put(f"{URL}recipes/{recipe['id']}/values/", values, format="json").status_code
        == 200
    )
    active = api_client.post(
        f"{URL}recipes/{recipe['id']}/activate/", {"reason": "P-1"}, format="json"
    )
    assert active.json()["status"] == "ACTIVE", active.content
    api_client.force_authenticate(technician)
    reading = api_client.post(
        f"{URL}machine-parameters/{pk}/readings/",
        {"value": "171", "product": str(product.pk)},
        format="json",
    )
    assert reading.status_code == 201, reading.content
    assert reading.json()["status"] == "IN_TOLERANCE"
    listed = api_client.get(URL + "machine-parameters/", {"asset": str(machine.pk)}).json()
    assert listed["results"][0]["last_reading"]["value"] == "171.0000"
    upload = SimpleUploadedFile("releves.csv", b"PRESS;190;;\nNOPE;1;;\n", content_type="text/csv")
    report = api_client.post(
        URL + "machine-parameters/import-readings/",
        {"asset": str(machine.pk), "file": upload},
        format="multipart",
    ).json()
    assert report["created"] == 1 and report["errors"][0]["line"] == 2


def test_programs_need_rights(api_client, technician, manager, machine):
    api_client.force_authenticate(technician)
    body = {
        "asset": str(machine.pk),
        "program_type": "PLC",
        "device": "S7-1500",
        "version_label": "V2",
    }
    assert api_client.post(URL + "controller-programs/", body, format="json").status_code == 403
    api_client.force_authenticate(manager)
    created = api_client.post(URL + "controller-programs/", body, format="json")
    assert created.status_code == 201, created.content
    assert created.json()["is_current"] is True
    api_client.force_authenticate(technician)
    assert (
        api_client.get(URL + "controller-programs/", {"asset": str(machine.pk)}).json()["count"]
        == 1
    )
