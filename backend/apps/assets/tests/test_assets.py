import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets, classes
from apps.common.exceptions import BusinessRuleError, StaleVersionError
from apps.core.tests.factories import SiteFactory
from apps.locations import services as locations

pytestmark = pytest.mark.django_db


def test_a_machine_is_installed_on_a_location_of_its_site(org, site, press):
    other_line = locations.create_location(
        site=SiteFactory(organisation=org), code="X", name="X", location_type="LINE"
    )
    with pytest.raises(ValidationError) as error:
        assets.create_asset(
            site=site,
            node_type="MACHINE",
            location=other_line,
            asset_class=press,
            code="PR-1",
            name="P",
            attributes={"force_t": 1},
        )
    assert error.value.message_dict["location"] == [
        "L'emplacement doit être sur le site de la machine."
    ]


def test_components_hang_below_a_machine(site, machine, motor):
    group = assets.create_asset(
        site=site,
        node_type="SUB_ASSEMBLY",
        parent=machine,
        code="PR-400-GH01",
        name="Groupe hydraulique",
    )
    pump_motor = assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=group,
        asset_class=motor,
        code="PR-400-GH01-M1",
        name="Moteur de pompe",
    )
    assert pump_motor.path.startswith(machine.path)
    assert assets.root_machine(pump_motor) == machine
    assert assets.effective_location(pump_motor) == machine.location
    assert (pump_motor.expected_life_value, pump_motor.expected_life_unit) == (40000, "HOURS")
    with pytest.raises(ValidationError):
        assets.create_asset(
            site=site, node_type="SUB_ASSEMBLY", parent=pump_motor, code="X1", name="X"
        )
    with pytest.raises(ValidationError):
        assets.create_asset(
            site=site, node_type="COMPONENT", asset_class=motor, code="X2", name="X"
        )


def test_a_component_lives_on_its_machines_site(org, machine, motor):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(
            site=SiteFactory(organisation=org),
            node_type="COMPONENT",
            parent=machine,
            asset_class=motor,
            code="M9",
            name="M",
        )
    assert error.value.message_dict["parent"] == ["Le parent doit être sur le même site."]


def test_the_family_kind_matches_the_node_type(site, line, motor):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(
            site=site, node_type="MACHINE", location=line, asset_class=motor, code="PR-2", name="P"
        )
    assert error.value.message_dict["asset_class"] == ["Choisissez une famille de machines."]


def test_attributes_follow_the_family(site, line, press):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(
            site=site,
            node_type="MACHINE",
            location=line,
            asset_class=press,
            code="PR-3",
            name="P",
            attributes={},
        )
    assert error.value.message_dict["attributes.force_t"] == ["Ce champ est obligatoire."]


def test_codes_are_unique_per_site_ignoring_case(site, machine, press):
    with pytest.raises(ValidationError) as error:
        assets.create_asset(
            site=site,
            node_type="MACHINE",
            asset_class=press,
            code="pr-400",
            name="Doublon",
            attributes={"force_t": 1},
        )
    assert error.value.message_dict["code"] == ["Ce code existe déjà sur ce site."]


def test_a_stale_version_is_refused(machine):
    assets.update_asset(machine, expected_version=1, name="Presse hydraulique 400 t")
    machine.refresh_from_db()
    assert machine.version == 2
    with pytest.raises(StaleVersionError):
        assets.update_asset(machine, expected_version=1, name="Écrasement")
    machine.refresh_from_db()
    assert machine.name == "Presse hydraulique 400 t"


def test_an_asset_with_components_cannot_be_deleted(site, machine, motor):
    assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor,
        code="PR-400-M1",
        name="Moteur",
    )
    with pytest.raises(BusinessRuleError) as error:
        assets.delete_asset(machine)
    assert error.value.code == "has_children"


def test_a_location_with_machines_cannot_be_deleted(line, machine):
    with pytest.raises(BusinessRuleError) as error:
        locations.delete_location(line)
    assert error.value.message == "1 machine(s) y sont installées."


def test_a_family_in_use_cannot_be_deleted(press, machine):
    with pytest.raises(BusinessRuleError) as error:
        classes.delete_class(press)
    assert error.value.code == "in_use"


def test_system_roles_receive_asset_permissions(make_member):
    from apps.core.rbac import has_perm_somewhere

    assert has_perm_somewhere(make_member("planner"), "assets.add_asset")
    for role in ("technician", "buyer", "requester"):
        member = make_member(role)
        assert has_perm_somewhere(member, "assets.view_asset")
        assert not has_perm_somewhere(member, "assets.change_asset")
    assert not has_perm_somewhere(make_member("hr"), "assets.view_asset")
