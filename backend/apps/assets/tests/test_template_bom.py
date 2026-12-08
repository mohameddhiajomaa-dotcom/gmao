from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.assets.models import Asset, BomLine, TemplateNode
from apps.assets.services import assets, bom, templates
from apps.common.exceptions import BusinessRuleError
from apps.inventory.services import items

pytestmark = pytest.mark.django_db


@pytest.fixture
def draft_with_bom(draft, catalogue):
    node = TemplateNode.objects.get(template=draft, code_suffix="-M1")
    templates.update_node(node, spare_item=catalogue["motor"])
    templates.add_bom_line(draft, item=catalogue["grease"], installed_quantity=Decimal("0.5"))
    templates.add_bom_line(
        draft, node=node, item=catalogue["bearing"], installed_quantity=2, position_ref="M1-1"
    )
    return draft


def test_lines_at_machine_level_and_on_a_node(draft_with_bom, catalogue):
    rows = list(draft_with_bom.bom_lines.order_by("position_ref"))
    assert [(row.node.code_suffix if row.node else None, row.item.name) for row in rows] == [
        (None, "Graisse EP2"),
        ("-M1", "Roulement 6205-2RS"),
    ]
    with pytest.raises(ValidationError) as error:
        templates.add_bom_line(draft_with_bom, item=catalogue["grease"], installed_quantity=1)
    assert error.value.message_dict["item"] == ["Cet article figure déjà à ce repère."]


def test_an_active_template_bom_is_frozen(draft_with_bom, catalogue):
    templates.activate(draft_with_bom)
    with pytest.raises(BusinessRuleError) as error:
        templates.add_bom_line(draft_with_bom, item=catalogue["seal"], installed_quantity=1)
    assert error.value.code == "not_draft"


def test_a_spare_item_belongs_to_a_component_node(draft, catalogue):
    cabinet = TemplateNode.objects.get(template=draft, code_suffix="-AR01")
    with pytest.raises(ValidationError) as error:
        templates.update_node(cabinet, spare_item=catalogue["motor"])
    assert error.value.message_dict["spare_item"] == [
        "La pièce de remplacement concerne un composant."
    ]


def test_instantiate_copies_the_bom_and_the_spare_items(draft_with_bom, site, catalogue):
    active = templates.activate(draft_with_bom)
    machine = templates.instantiate(active, site=site, code="RS-40", attributes={"axes": 6})
    assert [(line.item.name, line.source) for line in machine.bom_lines.all()] == [
        ("Graisse EP2", "TEMPLATE")
    ]
    motor = Asset.objects.get(code="RS-40-M1")
    assert [(line.item.name, line.position_ref) for line in motor.bom_lines.all()] == [
        ("Roulement 6205-2RS", "M1-1")
    ]
    assert motor.spare_item == catalogue["motor"]


def test_a_new_version_copies_the_bom_onto_the_copied_nodes(draft_with_bom):
    active = templates.activate(draft_with_bom)
    copy = templates.new_version(active)
    line = copy.bom_lines.get(node__isnull=False)
    assert (line.node.template, line.node.code_suffix) == (copy, "-M1")
    assert copy.bom_lines.count() == 2
    assert copy.nodes.get(code_suffix="-M1").spare_item is not None


def test_save_as_template_keeps_the_bom_and_the_spare_items(machine, pump_motor, catalogue):
    bom.add_line(machine, item=catalogue["grease"], installed_quantity=1)
    bom.add_line(pump_motor, item=catalogue["bearing"], installed_quantity=2, position_ref="M1-1")
    assets.update_asset(
        pump_motor, expected_version=pump_motor.version, spare_item=catalogue["motor"]
    )
    machine.refresh_from_db()
    template = templates.save_as_template(machine, code="PRS-400", name="Presse 400 t")
    node = template.nodes.get(code_suffix="-M1")
    assert node.spare_item == catalogue["motor"]
    assert sorted(
        (line.node.code_suffix if line.node else "", line.item.name)
        for line in template.bom_lines.all()
    ) == [("", "Graisse EP2"), ("-M1", "Roulement 6205-2RS")]


def test_an_item_used_only_by_a_template_cannot_be_deleted(draft_with_bom, catalogue):
    assert not BomLine.objects.exists()
    with pytest.raises(BusinessRuleError) as error:
        items.delete_item(catalogue["grease"])
    assert error.value.code == "in_use"
    assert "modèle" in str(error.value)


def test_the_template_bom_api(api_client, admin, make_member, draft, catalogue):
    url = f"/api/v1/machine-templates/{draft.id}/bom/"
    node = TemplateNode.objects.get(template=draft, code_suffix="-M1")
    api_client.force_authenticate(admin)
    payload = {
        "node": str(node.id),
        "item": str(catalogue["bearing"].id),
        "installed_quantity": "2",
        "position_ref": "M1-1",
    }
    response = api_client.post(url, payload, format="json")
    assert response.status_code == 201, response.json()
    assert (response.json()["node_suffix"], response.json()["item_code"]) == (
        "-M1",
        catalogue["bearing"].code,
    )
    nodes = api_client.get(f"/api/v1/machine-templates/{draft.id}/nodes/").json()
    assert "spare_item" in nodes[0]
    api_client.force_authenticate(make_member("technician"))
    assert len(api_client.get(url).json()) == 1
    assert api_client.post(url, payload, format="json").status_code == 403
