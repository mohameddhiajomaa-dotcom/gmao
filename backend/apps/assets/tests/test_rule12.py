import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets, bom, status
from apps.common.exceptions import BusinessRuleError
from apps.inventory.services import items

pytestmark = pytest.mark.django_db


@pytest.fixture
def plant(machine, pump_motor, press, motor, catalogue):
    """PR-400 : roulement (seulement là) sur son moteur, graisse (aussi sur PR-500), moteur de
    rechange (aussi pièce de remplacement sur PR-500). PR-500 a un composant avec un joint."""
    other = assets.create_asset(
        site=machine.site,
        node_type="MACHINE",
        asset_class=press,
        code="PR-500",
        name="Presse 500 t",
        attributes={"force_t": 500},
    )
    other_motor = assets.create_asset(
        site=machine.site,
        node_type="COMPONENT",
        parent=other,
        asset_class=motor,
        code="PR-500-M1",
        name="Moteur",
        spare_item=catalogue["motor"],
    )
    assets.update_asset(
        pump_motor, expected_version=pump_motor.version, spare_item=catalogue["motor"]
    )
    bom.add_line(pump_motor, item=catalogue["bearing"], installed_quantity=2)
    bom.add_line(machine, item=catalogue["grease"], installed_quantity=1)
    bom.add_line(other, item=catalogue["grease"], installed_quantity=1)
    bom.add_line(other_motor, item=catalogue["seal"], installed_quantity=1)
    return {"PR-400": machine, "PR-500": other, "PR-500-M1": other_motor}


def _state(item):
    item.refresh_from_db()
    return item.review_status


def test_decommissioning_flags_the_parts_used_only_there(plant, catalogue):
    status.change_status(plant["PR-400"], "DECOMMISSIONED", "Remplacée par PR-630")
    assert _state(catalogue["bearing"]) == "TO_REVIEW"
    assert "PR-400 réformé le" in catalogue["bearing"].review_reason
    assert "seul équipement à utiliser cet article" in catalogue["bearing"].review_reason
    assert _state(catalogue["grease"]) == "OK"  # aussi sur PR-500
    assert _state(catalogue["motor"]) == "OK"  # pièce de remplacement d'un composant actif


def test_a_component_decommissioned_alone_flags_its_own_parts(plant, catalogue):
    status.change_status(plant["PR-500-M1"], "DECOMMISSIONED", "Moteur détruit")
    assert _state(catalogue["seal"]) == "TO_REVIEW"
    assert _state(catalogue["motor"]) == "OK"  # encore remplacement du moteur de PR-400
    assert _state(catalogue["grease"]) == "OK"


def test_a_refused_decommissioning_flags_nothing(plant, catalogue):
    with pytest.raises(ValidationError):
        status.change_status(plant["PR-400"], "DECOMMISSIONED", "")
    assert _state(catalogue["bearing"]) == "OK"


def test_marking_an_item_reviewed(plant, catalogue):
    status.change_status(plant["PR-400"], "DECOMMISSIONED", "Remplacée")
    reviewed = items.mark_reviewed(catalogue["bearing"], note="Gardé pour la PR-630")
    assert (reviewed.review_status, reviewed.review_reason) == ("OK", "Gardé pour la PR-630")
    with pytest.raises(BusinessRuleError) as error:
        items.mark_reviewed(reviewed)
    assert error.value.code == "not_to_review"


def test_the_to_review_list_and_the_mark_reviewed_action(
    api_client, admin, make_member, plant, catalogue
):
    status.change_status(plant["PR-400"], "DECOMMISSIONED", "Remplacée")
    api_client.force_authenticate(admin)
    rows = api_client.get("/api/v1/items/to-review/").json()["results"]
    assert [row["name"] for row in rows] == ["Roulement 6205-2RS"]
    url = f"/api/v1/items/{catalogue['bearing'].id}/mark-reviewed/"
    api_client.force_authenticate(make_member("technician"))
    assert api_client.post(url, {"note": "x"}, format="json").status_code == 403
    api_client.force_authenticate(admin)
    response = api_client.post(url, {"note": "Gardé en stock"}, format="json")
    assert response.status_code == 200
    assert response.json()["review_status"] == "OK"
    assert api_client.get("/api/v1/items/to-review/").json()["count"] == 0
