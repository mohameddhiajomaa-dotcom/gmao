import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_perm_somewhere
from apps.core.tests.factories import SiteFactory
from apps.locations import services
from apps.locations.models import Location
from apps.locations.models import LocationType as T

pytestmark = pytest.mark.django_db


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org)


def make(site, code, location_type, parent=None, **extra):
    return services.create_location(
        site=site, parent=parent, code=code, name=code, location_type=location_type, **extra
    )


def test_a_level_can_be_skipped_but_not_reversed(site):
    building = make(site, "BAT-A", T.BUILDING)
    zone = make(site, "A-EMB", T.ZONE, parent=building)  # pas de niveau : permis
    with pytest.raises(ValidationError) as error:
        make(site, "A-N0", T.FLOOR, parent=zone)
    assert error.value.message_dict["parent"] == [
        "« Niveau » ne peut pas être placé sous « Zone ou atelier » "
        "(ordre : bâtiment, niveau, zone ou atelier, ligne, poste)."
    ]


def test_other_fits_anywhere_and_keeps_the_order_below_it(site):
    line = make(site, "L1", T.LINE)
    other = make(site, "STOCK", T.OTHER, parent=line)
    make(site, "P1", T.POSITION, parent=other)
    with pytest.raises(ValidationError):
        make(site, "Z1", T.ZONE, parent=other)  # le plus proche ancêtre rangé est une ligne


def test_the_path_lists_the_ancestors(site):
    building = make(site, "BAT-A", T.BUILDING)
    floor = make(site, "A-N0", T.FLOOR, parent=building, floor_number=0)
    zone = make(site, "A-EMB", T.ZONE, parent=floor)
    assert zone.path == f"{building.id.hex}/{floor.id.hex}/{zone.id.hex}/"
    assert zone.ancestor_ids == [building.id, floor.id]
    assert set(building.descendants()) == {floor, zone}


def test_codes_are_unique_per_site_ignoring_case(org, site):
    make(site, "BAT-A", T.BUILDING)
    with pytest.raises(ValidationError) as error:
        make(site, "bat-a", T.BUILDING)
    assert error.value.message_dict["code"] == ["Ce code existe déjà sur ce site."]
    make(SiteFactory(organisation=org), "BAT-A", T.BUILDING)  # autre site : permis


def test_the_parent_must_be_on_the_same_site(org, site):
    other_building = make(SiteFactory(organisation=org), "BAT-X", T.BUILDING)
    with pytest.raises(ValidationError) as error:
        make(site, "X-N0", T.FLOOR, parent=other_building)
    assert error.value.message_dict["parent"] == ["Le parent doit être sur le même site."]


def test_only_a_floor_has_a_floor_number(site):
    with pytest.raises(ValidationError) as error:
        make(site, "BAT-A", T.BUILDING, floor_number=1)
    assert error.value.message_dict["floor_number"] == ["Seul un niveau porte un numéro d'étage."]


def test_moving_a_location_rewrites_the_paths_below(site):
    building = make(site, "BAT-A", T.BUILDING)
    floor_0 = make(site, "A-N0", T.FLOOR, parent=building, floor_number=0)
    floor_1 = make(site, "A-N1", T.FLOOR, parent=building, floor_number=1)
    zone = make(site, "A-EMB", T.ZONE, parent=floor_0)
    line = make(site, "A-E1", T.LINE, parent=zone)

    services.move_location(zone, floor_1)

    line.refresh_from_db()
    assert line.path == f"{building.id.hex}/{floor_1.id.hex}/{zone.id.hex}/{line.id.hex}/"


def test_a_location_cannot_move_below_its_own_descendant(site):
    building = make(site, "BAT-A", T.BUILDING)
    floor = make(site, "A-N0", T.FLOOR, parent=building)
    with pytest.raises(ValidationError) as error:
        services.move_location(building, floor)
    assert "parent" in error.value.message_dict
    building.refresh_from_db()
    assert building.parent is None


def test_moving_checks_the_order_of_the_whole_subtree(site):
    other = make(site, "RESERVE", T.OTHER)
    make(site, "BAT-Z", T.BUILDING, parent=other)
    line = make(site, "L9", T.LINE)
    with pytest.raises(ValidationError):
        services.move_location(other, line)  # le bâtiment se retrouverait sous une ligne


def test_a_location_with_children_cannot_be_deleted(site):
    building = make(site, "BAT-A", T.BUILDING)
    make(site, "A-N0", T.FLOOR, parent=building)
    with pytest.raises(BusinessRuleError) as error:
        services.delete_location(building)
    assert error.value.code == "has_children"


def test_a_registered_usage_check_blocks_deletion(site, monkeypatch):
    monkeypatch.setattr(
        services, "_usage_checks", [lambda location: "3 machines y sont installées."]
    )
    building = make(site, "BAT-A", T.BUILDING)
    with pytest.raises(BusinessRuleError) as error:
        services.delete_location(building)
    assert (error.value.code, error.value.message) == ("in_use", "3 machines y sont installées.")


def test_deleting_is_logical_and_frees_the_code(site):
    services.delete_location(make(site, "BAT-A", T.BUILDING))
    assert Location.all_objects.filter(code="BAT-A").exists()
    make(site, "BAT-A", T.BUILDING)


def test_system_roles_receive_location_permissions(make_member):
    assert has_perm_somewhere(make_member("maintenance_manager"), "locations.add_location")
    technician = make_member("technician")
    assert has_perm_somewhere(technician, "locations.view_location")
    assert not has_perm_somewhere(technician, "locations.add_location")
    assert not has_perm_somewhere(make_member("buyer"), "locations.view_location")
