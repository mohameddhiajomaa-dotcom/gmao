import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import templates
from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db
URL = "/api/v1/machine-templates/"


def test_required_family_attributes_may_stay_empty_in_a_template(draft):
    assert draft.attributes == {}
    assert draft.machine_defaults == {"installed_power_kw": "12.00"}


def test_machine_defaults_are_checked_and_normalised(org, robot):
    template = templates.create_template(
        organisation=org,
        asset_class=robot,
        code="ROB-X",
        name="X",
        machine_defaults={"weight_kg": "1068", "shifts_per_day": "2", "colour": "bleu"},
    )
    assert template.machine_defaults == {"weight_kg": "1068.0", "shifts_per_day": 2}
    with pytest.raises(ValidationError) as error:
        templates.create_template(
            organisation=org,
            asset_class=robot,
            code="ROB-Y",
            name="Y",
            machine_defaults={"installed_power_kw": "beaucoup"},
        )
    assert "machine_defaults.installed_power_kw" in error.value.message_dict


def test_a_component_node_takes_the_life_of_its_type(draft):
    node = draft.nodes.get(code_suffix="-M1")
    assert (node.expected_life_value, node.expected_life_unit) == (40000, "HOURS")


def test_a_sub_assembly_does_not_go_below_a_component(draft):
    motor_node = draft.nodes.get(code_suffix="-M1")
    with pytest.raises(ValidationError) as error:
        templates.add_node(
            draft,
            parent=motor_node,
            code_suffix="-M1-X",
            name="X",
            node_type="SUB_ASSEMBLY",
            sequence=1,
        )
    assert error.value.message_dict["parent"] == [
        "Un sous-ensemble ne se place pas sous un composant."
    ]


def test_an_active_template_is_read_only(draft):
    templates.activate(draft)
    with pytest.raises(BusinessRuleError) as error:
        templates.add_node(
            draft, code_suffix="-M2", name="Moteur axe 2", node_type="SUB_ASSEMBLY", sequence=3
        )
    assert error.value.code == "not_draft"


def test_activating_a_new_version_retires_the_previous_one(draft):
    templates.activate(draft)
    second = templates.new_version(draft)
    assert (second.version, second.status, second.nodes.count()) == (2, "DRAFT", 3)
    assert second.nodes.get(code_suffix="-AR01-M1").parent.code_suffix == "-AR01"
    templates.activate(second)
    draft.refresh_from_db()
    assert draft.status == "OBSOLETE"


def test_only_one_draft_per_code(draft):
    templates.activate(draft)
    templates.new_version(draft)
    with pytest.raises(BusinessRuleError) as error:
        templates.new_version(draft)
    assert error.value.code == "draft_exists"


def test_a_code_belongs_to_one_template(org, robot, draft):
    with pytest.raises(ValidationError) as error:
        templates.create_template(organisation=org, asset_class=robot, code="rob-kr210", name="X")
    assert error.value.message_dict["code"] == ["Un modèle porte déjà ce code."]


def test_a_node_cannot_move_below_its_own_descendant(draft):
    cabinet = draft.nodes.get(code_suffix="-AR01")
    fan = draft.nodes.get(code_suffix="-AR01-M1")
    with pytest.raises(ValidationError):
        templates.update_node(cabinet, parent=fan)


def test_a_suffix_is_unique_in_the_template(api_client, admin, draft, motor):
    api_client.force_authenticate(admin)
    payload = {
        "code_suffix": "-m1",
        "name": "Doublon",
        "node_type": "COMPONENT",
        "asset_class": str(motor.id),
        "sequence": 9,
    }
    body = api_client.post(f"{URL}{draft.id}/nodes/", payload, format="json").json()
    assert body["errors"]["code_suffix"] == ["Ce suffixe existe déjà dans le modèle."]


def test_the_api_lists_nodes_in_tree_order_with_counts(api_client, admin, draft):
    api_client.force_authenticate(admin)
    nodes = api_client.get(f"{URL}{draft.id}/nodes/").json()
    assert [n["code_suffix"] for n in nodes] == ["-M1", "-AR01", "-AR01-M1"]
    body = api_client.get(f"{URL}{draft.id}/").json()
    assert (body["sub_assembly_count"], body["component_count"], body["machine_count"]) == (
        1,
        2,
        0,
    )


def test_the_api_activates_and_creates_a_new_version(api_client, admin, draft):
    api_client.force_authenticate(admin)
    assert api_client.post(f"{URL}{draft.id}/activate/").json()["status"] == "ACTIVE"
    response = api_client.post(f"{URL}{draft.id}/new-version/")
    assert (response.status_code, response.json()["version"]) == (201, 2)
    edit = api_client.patch(f"{URL}{draft.id}/", {"name": "Autre"}, format="json").json()
    assert edit["code"] == "not_draft"


def test_a_technician_reads_and_a_site_limited_manager_cannot_create(
    api_client, make_member, org, robot, draft
):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(URL).json()["count"] == 1
    api_client.force_authenticate(
        make_member("maintenance_manager", site=SiteFactory(organisation=org))
    )
    payload = {"asset_class": str(robot.id), "code": "ROB-X", "name": "X"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_versions_endpoint_lists_every_version(api_client, admin, draft):
    templates.activate(draft)
    templates.new_version(draft)
    api_client.force_authenticate(admin)
    versions = api_client.get(f"{URL}{draft.id}/versions/").json()
    assert [v["version"] for v in versions] == [2, 1]


def test_a_family_used_by_a_template_cannot_be_deleted(robot, draft):
    from apps.assets.services import classes

    with pytest.raises(BusinessRuleError) as error:
        classes.delete_class(robot)
    assert error.value.code == "in_use"
