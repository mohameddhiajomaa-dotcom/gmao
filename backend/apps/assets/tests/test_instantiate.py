from datetime import date
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.assets.models import Asset, TemplateNode
from apps.assets.services import assets, templates
from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db


def test_a_machine_copies_the_whole_tree(active, site, line):
    machine = templates.instantiate(
        active,
        site=site,
        location=line,
        code="RS-21",
        serial_number="KR-0001",
        commissioning_date=date(2025, 3, 1),
        attributes={"axes": 6},
    )
    children = Asset.objects.filter(path__startswith=machine.path).exclude(pk=machine.pk)
    assert sorted(children.values_list("code", flat=True)) == [
        "RS-21-AR01",
        "RS-21-AR01-M1",
        "RS-21-M1",
    ]
    assert Asset.objects.get(code="RS-21-AR01-M1").parent.code == "RS-21-AR01"
    assert (machine.name, machine.installed_power_kw, machine.template_version) == (
        "Robot KUKA KR 210",
        Decimal("12.00"),
        1,
    )
    assert (machine.location, machine.serial_number, machine.template) == (line, "KR-0001", active)
    assert set(children.values_list("installed_on", flat=True)) == {date(2025, 3, 1)}
    assert Asset.objects.get(code="RS-21-M1").expected_life_value == 40000


def test_required_attributes_are_asked_at_creation(active, site):
    with pytest.raises(ValidationError) as error:
        templates.instantiate(active, site=site, code="RS-22")
    assert error.value.message_dict == {"attributes.axes": ["Ce champ est obligatoire."]}


def test_a_taken_code_creates_nothing(active, site):
    assets.create_asset(
        site=site,
        node_type="MACHINE",
        asset_class=active.asset_class,
        code="RS-23-M1",
        name="Intrus",
        attributes={"axes": 6},
    )
    with pytest.raises(ValidationError) as error:
        templates.instantiate(active, site=site, code="RS-23", attributes={"axes": 6})
    assert error.value.message_dict["code"] == ["Ces codes existent déjà sur le site : RS-23-M1."]
    assert not Asset.objects.filter(code="RS-23").exists()


def test_a_failing_extension_rolls_everything_back(active, site, monkeypatch):
    def boom(template, machine, nodes):
        raise RuntimeError("extension en échec")

    monkeypatch.setattr(templates, "_extensions", [boom])
    with pytest.raises(RuntimeError):
        templates.instantiate(active, site=site, code="RS-24", attributes={"axes": 6})
    assert not Asset.objects.filter(code__startswith="RS-24").exists()


def test_extensions_receive_the_node_map(active, site, monkeypatch):
    seen = {}

    def record(template, machine, nodes):
        for node_id, asset in nodes.items():
            seen[TemplateNode.objects.get(pk=node_id).code_suffix] = asset.code

    monkeypatch.setattr(templates, "_extensions", [record])
    templates.instantiate(active, site=site, code="RS-25", attributes={"axes": 6})
    assert seen == {"-M1": "RS-25-M1", "-AR01": "RS-25-AR01", "-AR01-M1": "RS-25-AR01-M1"}


def test_a_new_version_does_not_change_existing_machines(active, site, motor):
    machine = templates.instantiate(active, site=site, code="RS-26", attributes={"axes": 6})
    second = templates.new_version(active)
    templates.add_node(
        second,
        code_suffix="-M2",
        name="Moteur axe 2",
        node_type="COMPONENT",
        asset_class=motor,
        sequence=3,
    )
    templates.activate(second)
    assert not Asset.objects.filter(code="RS-26-M2").exists()
    machine.refresh_from_db()
    assert machine.template_version == 1


def test_a_draft_cannot_be_instantiated(draft, site):
    with pytest.raises(BusinessRuleError) as error:
        templates.instantiate(draft, site=site, code="RS-27", attributes={"axes": 6})
    assert error.value.code == "not_active"


def test_a_site_limited_planner_instantiates_on_his_site_only(
    api_client, make_member, org, active, site
):
    other = SiteFactory(organisation=org)
    api_client.force_authenticate(make_member("planner", site=site))
    url = f"/api/v1/machine-templates/{active.id}/instantiate/"
    payload = {"site": str(site.id), "code": "RS-28", "attributes": {"axes": 6}}
    ok = api_client.post(url, payload, format="json")
    assert (ok.status_code, ok.json()["template_code"], ok.json()["template_version"]) == (
        201,
        "ROB-KR210",
        1,
    )
    payload = {"site": str(other.id), "code": "RS-29", "attributes": {"axes": 6}}
    refused = api_client.post(url, payload, format="json")
    assert "site" in refused.json()["errors"]


def test_assets_can_be_filtered_by_template_across_versions(api_client, admin, active, site):
    templates.instantiate(active, site=site, code="RS-30", attributes={"axes": 6})
    second = templates.new_version(active)
    templates.activate(second)
    templates.instantiate(second, site=site, code="RS-31", attributes={"axes": 6})
    api_client.force_authenticate(admin)
    rows = api_client.get(
        "/api/v1/assets/", {"template": str(active.id), "node_type": "MACHINE"}
    ).json()["results"]
    assert [r["code"] for r in rows] == ["RS-30", "RS-31"]
