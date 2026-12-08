from decimal import Decimal

import pytest

from apps.assets.services import assets, templates
from apps.common.exceptions import BusinessRuleError

pytestmark = pytest.mark.django_db


@pytest.fixture
def machine_with_tree(site, machine, motor):
    """PR-400 : 850 TND/h d'arrêt, un groupe hydraulique et son moteur."""
    assets.update_asset(machine, expected_version=1, downtime_cost_per_hour=Decimal("850"))
    group = assets.create_asset(
        site=site, node_type="SUB_ASSEMBLY", parent=machine, code="PR-400-GH01", name="Groupe"
    )
    assets.create_asset(
        site=site,
        node_type="COMPONENT",
        parent=group,
        asset_class=motor,
        code="PR-400-GH01-M1",
        name="Moteur de pompe",
    )
    machine.refresh_from_db()
    return machine


def test_a_machine_becomes_a_draft_template(machine_with_tree):
    template = templates.save_as_template(
        machine_with_tree, code="PRS-H400", name="Presse hydraulique 400 t"
    )
    assert (template.status, template.version, template.asset_class, template.attributes) == (
        "DRAFT",
        1,
        machine_with_tree.asset_class,
        {"force_t": 400},
    )
    assert template.machine_defaults["downtime_cost_per_hour"] == "850.000"
    assert sorted(template.nodes.values_list("code_suffix", flat=True)) == ["-GH01", "-GH01-M1"]
    assert template.nodes.get(code_suffix="-GH01-M1").parent.code_suffix == "-GH01"
    assert template.nodes.get(code_suffix="-GH01-M1").expected_life_value == 40000


def test_foreign_codes_get_a_dash_and_collisions_a_number(site, machine_with_tree, motor):
    for code in ("MOT-SPARE", "PR-400-MOT-SPARE"):
        assets.create_asset(
            site=site,
            node_type="COMPONENT",
            parent=machine_with_tree,
            asset_class=motor,
            code=code,
            name="Moteur",
        )
    template = templates.save_as_template(machine_with_tree, code="PRS-X", name="X")
    suffixes = set(template.nodes.values_list("code_suffix", flat=True))
    assert {"-MOT-SPARE", "-MOT-SPARE-2"} <= suffixes


def test_only_a_machine_is_saved_as_a_template(machine_with_tree):
    component = machine_with_tree.children.first()
    with pytest.raises(BusinessRuleError) as error:
        templates.save_as_template(component, code="X", name="X")
    assert error.value.code == "not_a_machine"


def test_the_api_saves_and_needs_an_all_sites_role(
    api_client, admin, make_member, site, machine_with_tree
):
    url = f"/api/v1/assets/{machine_with_tree.id}/save-as-template/"
    api_client.force_authenticate(make_member("planner", site=site))
    assert api_client.post(url, {"code": "PRS-Y", "name": "Y"}, format="json").status_code == 403
    api_client.force_authenticate(admin)
    response = api_client.post(url, {"code": "PRS-Y", "name": "Y"}, format="json")
    assert (
        response.status_code,
        response.json()["status"],
        response.json()["component_count"],
    ) == (
        201,
        "DRAFT",
        1,
    )
