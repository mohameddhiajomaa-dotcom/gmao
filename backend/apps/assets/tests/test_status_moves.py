import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets, movements, status
from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import SiteFactory
from apps.locations import services as locations

pytestmark = pytest.mark.django_db
URL = "/api/v1/assets/"


def test_a_breakdown_keeps_its_reason_and_time(machine):
    status.change_status(machine, "BROKEN_DOWN", "Fuite sur le vérin principal")
    machine.refresh_from_db()
    assert (machine.status, machine.status_reason) == (
        "BROKEN_DOWN",
        "Fuite sur le vérin principal",
    )
    assert machine.status_changed_at is not None
    assert machine.version == 2


def test_the_same_status_is_refused(machine):
    with pytest.raises(BusinessRuleError) as error:
        status.change_status(machine, "IN_SERVICE")
    assert error.value.code == "same_status"


def test_decommissioning_needs_a_reason_reaches_components_and_is_final(site, machine, motor):
    component = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor,
        code="PR-400-M1",
        name="Moteur",
    )
    with pytest.raises(ValidationError) as error:
        status.change_status(machine, "DECOMMISSIONED")
    assert error.value.message_dict["reason"] == ["Indiquez le motif de la réforme."]
    status.change_status(machine, "DECOMMISSIONED", "Remplacée par PR-630")
    component.refresh_from_db()
    assert (component.status, component.status_reason) == ("DECOMMISSIONED", "Remplacée par PR-630")
    with pytest.raises(BusinessRuleError) as error:
        status.change_status(machine, "IN_SERVICE")
    assert error.value.code == "already_decommissioned"


def test_moving_a_machine_records_a_movement(site, line, machine, admin):
    target = locations.create_location(
        site=site, code="A-E2", name="Ligne E2", location_type="LINE"
    )
    movement = movements.move_asset(machine, location=target, reason="Réimplantation", user=admin)
    machine.refresh_from_db()
    assert machine.location == target
    assert (movement.from_location, movement.to_location, movement.moved_by, movement.reason) == (
        line,
        target,
        admin,
        "Réimplantation",
    )


def test_a_machine_can_be_uninstalled(machine):
    movement = movements.move_asset(machine, location=None, reason="Mise en réserve")
    machine.refresh_from_db()
    assert machine.location is None and movement.to_location is None


def test_moving_to_the_same_place_is_refused(line, machine):
    with pytest.raises(BusinessRuleError) as error:
        movements.move_asset(machine, location=line)
    assert error.value.code == "same_location"


def test_moving_to_another_site_is_refused(org, machine):
    elsewhere = locations.create_location(
        site=SiteFactory(organisation=org), code="C-A1", name="A1", location_type="LINE"
    )
    with pytest.raises(ValidationError) as error:
        movements.move_asset(machine, location=elsewhere)
    assert error.value.message_dict["location"] == [
        "Le déplacement reste sur le site de la machine."
    ]


def test_moving_a_component_to_another_machine_moves_its_subtree(site, press, machine, motor):
    other = assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=press,
        code="PR-630",
        name="P",
        attributes={"force_t": 630},
    )
    group = assets.create_asset(
        site=site, node_type="SUB_ASSEMBLY", parent=machine, code="GH01", name="Groupe"
    )
    pump = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=group,
        asset_class=motor,
        code="GH01-M1",
        name="Moteur",
    )
    movement = movements.move_asset(group, parent=other)
    pump.refresh_from_db()
    assert pump.path.startswith(other.path)
    assert (movement.from_parent, movement.to_parent) == (machine, other)


def test_an_element_cannot_move_below_itself(site, machine):
    group = assets.create_asset(
        site=site, node_type="SUB_ASSEMBLY", parent=machine, code="GH01", name="Groupe"
    )
    inner = assets.create_asset(
        site=site, node_type="SUB_ASSEMBLY", parent=group, code="GH02", name="Sous-groupe"
    )
    with pytest.raises(ValidationError) as error:
        movements.move_asset(group, parent=inner)
    assert error.value.message_dict["parent"] == [
        "Un élément ne peut pas être placé sous lui-même ou sous l'un de ses descendants."
    ]


def test_a_decommissioned_machine_does_not_move(machine):
    status.change_status(machine, "DECOMMISSIONED", "Hors d'usage")
    with pytest.raises(BusinessRuleError) as error:
        movements.move_asset(machine, location=None)
    assert error.value.code == "decommissioned"


def test_the_api_moves_and_lists_movements(api_client, admin, make_member, site, machine):
    target = locations.create_location(site=site, code="A-E2", name="E2", location_type="LINE")
    api_client.force_authenticate(make_member("technician"))
    payload = {"location": str(target.id)}
    assert api_client.post(f"{URL}{machine.id}/move/", payload, format="json").status_code == 403
    api_client.force_authenticate(admin)
    payload = {"location": str(target.id), "reason": "Ligne E2"}
    assert api_client.post(f"{URL}{machine.id}/move/", payload, format="json").status_code == 201
    rows = api_client.get(f"{URL}{machine.id}/movements/").json()["results"]
    assert (rows[0]["to_location"]["code"], rows[0]["from_location"]["code"]) == ("A-E2", "A-E1")
    assert (rows[0]["moved_by"]["id"], rows[0]["reason"]) == (str(admin.id), "Ligne E2")


def test_the_api_changes_the_status(api_client, admin, machine):
    api_client.force_authenticate(admin)
    payload = {"status": "STOPPED", "reason": "Attente de pièces"}
    body = api_client.post(f"{URL}{machine.id}/change-status/", payload, format="json").json()
    assert (body["status"], body["status_reason"], body["version"]) == (
        "STOPPED",
        "Attente de pièces",
        2,
    )
