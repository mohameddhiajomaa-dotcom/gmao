"""API du remplacement de composant et de l'historique des poses (lot 12.1)."""

from decimal import Decimal

import pytest

from apps.assets.services import assets
from apps.core.models import LookupValue
from apps.core.tests.factories import OrganisationFactory
from apps.work.services import components

pytestmark = pytest.mark.django_db
D = Decimal
URL = "/api/v1/work-orders/"


def _body(component, reason, **extra):
    return {"component": str(component.id), "removal_reason": str(reason.id), **extra}


@pytest.fixture
def assigned(make_wo, manager_user, move, technician):
    """OT en cours dont le technicien est le responsable."""
    from apps.work.models import BaseState as S

    return move(make_wo(lead_employee=technician), manager_user, S.APPROVED, S.IN_PROGRESS)


def test_technician_executing_replaces_a_component(
    api_client, technician_user, assigned, fitted, motor, in_stock, breakage
):
    api_client.force_authenticate(technician_user)
    response = api_client.post(
        f"{URL}{assigned.id}/replace-component/",
        _body(fitted, breakage, removal_comment="Bobinage grillé"),
        format="json",
    )
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["asset_code"], body["item_code"], body["mount_work_order_code"]) == (
        fitted.code,
        motor.code,
        assigned.code,
    )
    assert body["part_cost"] == "100.000"
    assert body["replaced"]["removal_reason_label"] == "Casse"
    assert body["replaced"]["removal_comment"] == "Bobinage grillé"


def test_storekeeper_may_replace_requester_may_not(
    api_client, make_member, site, running, fitted, in_stock, breakage
):
    requester = make_member("requester", site)
    api_client.force_authenticate(requester)
    url = f"{URL}{running.id}/replace-component/"
    assert api_client.post(url, _body(fitted, breakage), format="json").status_code in (403, 404)
    api_client.force_authenticate(make_member("storekeeper", site))
    response = api_client.post(url, _body(fitted, breakage), format="json")
    assert response.status_code == 201, response.json()


def test_shortage_returns_400_with_the_available_quantity(
    api_client, manager_user, running, fitted, in_stock, breakage
):
    api_client.force_authenticate(manager_user)
    response = api_client.post(
        f"{URL}{running.id}/replace-component/",
        _body(fitted, breakage, quantity="5"),
        format="json",
    )
    assert response.status_code == 400
    assert "3" in response.json()["errors"]["quantity"][0]


def test_reason_must_be_a_removal_reason_of_the_organisation(
    api_client, org, manager_user, running, fitted, in_stock, breakage
):
    api_client.force_authenticate(manager_user)
    url = f"{URL}{running.id}/replace-component/"
    wrong_list = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    foreign = LookupValue.objects.create(
        organisation=OrganisationFactory(), domain="removal_reason", code="X", label_fr="X"
    )
    inactive = LookupValue.objects.create(
        organisation=org, domain="removal_reason", code="OLD", label_fr="Ancien", is_active=False
    )
    for reason in (wrong_list, foreign, inactive):
        response = api_client.post(url, _body(fitted, reason), format="json")
        assert response.status_code == 400
        assert "removal_reason" in response.json()["errors"]


def test_replacements_and_replaceable_components_of_a_work_order(
    api_client, manager_user, running, fitted, motor, in_stock, breakage
):
    api_client.force_authenticate(manager_user)
    rows = api_client.get(f"{URL}{running.id}/replaceable-components/").json()
    assert [(row["code"], row["spare_item_code"], row["available"]) for row in rows] == [
        (fitted.code, motor.code, "3.000")
    ]
    api_client.post(f"{URL}{running.id}/replace-component/", _body(fitted, breakage), format="json")
    assert api_client.get(f"{URL}{running.id}/replaceable-components/").json()[0]["available"] == (
        "2.000"
    )
    [row] = api_client.get(f"{URL}{running.id}/replacements/").json()
    assert row["asset_code"] == fitted.code and row["replaced"]["removal_reason_label"] == "Casse"


# Historique des poses sur la fiche (servi par `assets`)


def test_component_history(api_client, manager_user, running, fitted, in_stock, breakage):
    components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage
    )
    api_client.force_authenticate(manager_user)
    response = api_client.get(f"/api/v1/assets/{fitted.id}/mounting-history/")
    assert response.status_code == 200, response.json()
    rows = response.json()["results"]
    assert len(rows) == 2
    assert rows[0]["removed_at"] is None and rows[1]["removal_reason_label"] == "Casse"
    assert rows[1]["removal_work_order_code"] == running.code


def test_machine_history_covers_its_tree(
    api_client, manager_user, running, fitted, machine, motor_type, site, in_stock, breakage, motor
):
    second = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor_type,
        code="PR-400-M2",
        name="Moteur secondaire",
        spare_item=motor,
    )
    for node in (fitted, second):
        components.replace_component(
            running, user=manager_user, component=node, removal_reason=breakage
        )
    api_client.force_authenticate(manager_user)
    rows = api_client.get(f"/api/v1/assets/{machine.id}/mounting-history/").json()["results"]
    assert {row["asset_code"] for row in rows} == {fitted.code, second.code}
    assert len(rows) == 4


def test_other_site_is_hidden(api_client, make_member, other_site, fitted):
    api_client.force_authenticate(make_member("technician", other_site))
    assert api_client.get(f"/api/v1/assets/{fitted.id}/mounting-history/").status_code == 404


# Lot 20.1 (E74) : pose d'une unité sérialisée par l'API.


def test_replace_component_with_a_serial_unit(
    api_client, manager_user, running, fitted, motor, store
):
    from apps.inventory.models import SerialUnit
    from apps.inventory.services import items, stock

    items.update_item(motor, tracking="SERIAL")
    stock.receive(motor, store, 1, "100", user=None, serial_numbers=["S-1"])
    unit = SerialUnit.objects.get(serial_number="S-1")
    reason = LookupValue.objects.get(
        organisation=motor.organisation, domain="removal_reason", code="CASSE"
    )
    api_client.force_authenticate(manager_user)
    listing = api_client.get(f"/api/v1/work-orders/{running.pk}/replaceable-components/")
    row = next(row for row in listing.data if row["id"] == str(fitted.pk))
    assert (row["tracking"], row["units_available"], row["mounted_unit"]) == ("SERIAL", 1, None)
    response = api_client.post(
        f"/api/v1/work-orders/{running.pk}/replace-component/",
        {
            "component": str(fitted.pk),
            "removal_reason": str(reason.pk),
            "serial_unit": str(unit.pk),
            "removed_serial_number": "OLD-1",
            "removed_unit_destination": "REPAIR",
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["serial_number"] == "S-1"
    assert response.data["replaced"]["serial_number"] == "OLD-1"
    listing = api_client.get(f"/api/v1/work-orders/{running.pk}/replaceable-components/")
    row = next(row for row in listing.data if row["id"] == str(fitted.pk))
    assert row["mounted_unit"]["serial_number"] == "S-1"
    tree = api_client.get(f"/api/v1/assets/tree/?parent={fitted.parent_id}")
    node = next(node for node in tree.data if node["id"] == str(fitted.pk))
    assert node["mounted_serial"] == "S-1"


def test_declare_mounted_unit_api(api_client, manager_user, fitted, motor):
    from apps.inventory.services import items

    items.update_item(motor, tracking="SERIAL")
    api_client.force_authenticate(manager_user)
    response = api_client.post(
        f"/api/v1/assets/{fitted.pk}/mounted-unit/",
        {"serial_number": "m-9", "usage_since_repair": "120"},
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.data["serial_number"] == "M-9"
