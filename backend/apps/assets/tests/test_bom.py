from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import assets, bom, status
from apps.common.exceptions import BusinessRuleError
from apps.core.models import UnitOfMeasure
from apps.core.tests.factories import OrganisationFactory, SiteFactory
from apps.inventory.services import categories, items

pytestmark = pytest.mark.django_db


def test_a_line_records_the_installed_quantity_and_its_position(machine, catalogue):
    line = bom.add_line(
        machine, item=catalogue["bearing"], installed_quantity=Decimal("2"), position_ref="A-12"
    )
    assert (line.installed_quantity, line.position_ref, line.source) == (2, "A-12", "MANUAL")


def test_the_installed_quantity_must_be_positive(machine, catalogue):
    with pytest.raises(ValidationError) as error:
        bom.add_line(machine, item=catalogue["bearing"], installed_quantity=Decimal("0"))
    assert error.value.message_dict["installed_quantity"] == [
        "La quantité installée doit être positive."
    ]


def test_an_item_appears_once_per_position(machine, catalogue):
    bom.add_line(machine, item=catalogue["bearing"], installed_quantity=1, position_ref="A-12")
    with pytest.raises(ValidationError) as error:
        bom.add_line(machine, item=catalogue["bearing"], installed_quantity=3, position_ref="a-12")
    assert error.value.message_dict["item"] == ["Cet article figure déjà à ce repère."]
    other = bom.add_line(
        machine, item=catalogue["bearing"], installed_quantity=1, position_ref="B-3"
    )
    assert other.position_ref == "B-3"


def test_the_bom_of_a_decommissioned_machine_is_frozen(machine, catalogue):
    line = bom.add_line(machine, item=catalogue["bearing"], installed_quantity=1)
    status.change_status(machine, "DECOMMISSIONED", "Remplacée")
    machine.refresh_from_db()
    with pytest.raises(BusinessRuleError) as error:
        bom.add_line(machine, item=catalogue["grease"], installed_quantity=1)
    assert error.value.code == "decommissioned"
    with pytest.raises(BusinessRuleError):
        bom.update_line(line, installed_quantity=Decimal("4"))


def test_the_spare_parts_of_a_machine_gather_its_tree(machine, pump_motor, catalogue):
    bom.add_line(machine, item=catalogue["grease"], installed_quantity=Decimal("0.5"))
    bom.add_line(pump_motor, item=catalogue["bearing"], installed_quantity=2, position_ref="M1-1")
    assets.update_asset(
        pump_motor, expected_version=pump_motor.version, spare_item=catalogue["motor"]
    )
    rows = bom.spare_parts(machine)
    assert [
        (row["kind"], row["asset_code"], row["item_name"], row["installed_quantity"])
        for row in rows
    ] == [
        ("BOM", "PR-400", "Graisse EP2", Decimal("0.500")),
        ("BOM", "PR-400-M1", "Roulement 6205-2RS", Decimal("2.000")),
        ("SPARE", "PR-400-M1", "Moteur 4 kW", Decimal("1")),
    ]
    assert [row["item_name"] for row in bom.spare_parts(pump_motor)] == [
        "Roulement 6205-2RS",
        "Moteur 4 kW",
    ]


def test_where_used_is_limited_to_the_given_sites(org, machine, press, catalogue):
    other_site = SiteFactory(organisation=org, code="SOU")
    other = assets.create_asset(
        site=other_site,
        node_type="MACHINE",
        asset_class=press,
        code="PR-630",
        name="Presse 630 t",
        attributes={"force_t": 630},
    )
    bom.add_line(machine, item=catalogue["bearing"], installed_quantity=2)
    bom.add_line(other, item=catalogue["bearing"], installed_quantity=4)
    everywhere = bom.where_used(catalogue["bearing"], sites=None)
    assert sorted(row["asset_code"] for row in everywhere) == ["PR-400", "PR-630"]
    only_sfx = bom.where_used(catalogue["bearing"], sites={machine.site_id})
    assert [(row["machine_code"], row["installed_quantity"]) for row in only_sfx] == [
        ("PR-400", Decimal("2.000"))
    ]


def test_a_spare_item_belongs_to_a_component(machine, catalogue):
    with pytest.raises(ValidationError) as error:
        assets.update_asset(
            machine, expected_version=machine.version, spare_item=catalogue["motor"]
        )
    assert error.value.message_dict["spare_item"] == [
        "La pièce de remplacement concerne un composant."
    ]


def test_an_item_from_another_organisation_is_refused(machine):
    foreign_org = OrganisationFactory()
    family = categories.create_category(
        organisation=foreign_org, code="MEC", name="M", technical_family="MECHANICAL"
    )
    sub = categories.create_category(organisation=foreign_org, parent=family, code="ROU", name="R")
    foreign = items.create_item(
        organisation=foreign_org,
        category=sub,
        stock_unit=UnitOfMeasure.objects.get(organisation=foreign_org, code="pce"),
        name="Étranger",
    )
    with pytest.raises(ValidationError) as error:
        bom.add_line(machine, item=foreign, installed_quantity=1)
    assert "item" in error.value.message_dict


def test_an_item_in_use_cannot_be_deleted_even_on_a_decommissioned_machine(
    machine, pump_motor, catalogue
):
    bom.add_line(pump_motor, item=catalogue["bearing"], installed_quantity=2)
    status.change_status(machine, "DECOMMISSIONED", "Remplacée")
    with pytest.raises(BusinessRuleError) as error:
        items.delete_item(catalogue["bearing"])
    assert error.value.code == "in_use"
    assert str(error.value) == "Utilisé sur 1 machine(s) ou composant(s)."


def test_a_spare_item_also_counts_as_a_use(pump_motor, catalogue):
    assets.update_asset(
        pump_motor, expected_version=pump_motor.version, spare_item=catalogue["motor"]
    )
    with pytest.raises(BusinessRuleError):
        items.delete_item(catalogue["motor"])
    items.delete_item(catalogue["seal"])  # un article sans usage se supprime
