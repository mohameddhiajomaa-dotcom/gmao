import pytest

from apps.assets.services import assets, classes
from apps.core.tests.factories import SiteFactory
from apps.locations import services as locations


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def line(site):
    return locations.create_location(site=site, code="A-E1", name="Ligne E1", location_type="LINE")


@pytest.fixture
def press(org):
    family = classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="PRS", name="Presse"
    )
    family.attributes.create(
        code="force_t", label="Force (t)", data_type="NUMBER", required=True, rank=1
    )
    return family


@pytest.fixture
def motor(org):
    return classes.create_class(
        organisation=org,
        kind="COMPONENT_TYPE",
        code="MOT",
        name="Moteur",
        default_life_value=40000,
        default_life_unit="HOURS",
    )


@pytest.fixture
def machine(site, line, press):
    return assets.create_asset(
        site=site,
        node_type="MACHINE",
        location=line,
        asset_class=press,
        code="PR-400",
        name="Presse 400 t",
        attributes={"force_t": 400},
    )


@pytest.fixture
def robot(org):
    family = classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="ROB", name="Robot de soudure"
    )
    family.attributes.create(code="axes", label="Axes", data_type="NUMBER", required=True, rank=1)
    return family


@pytest.fixture
def draft(org, robot, motor):
    """Modèle brouillon : un moteur à la racine, une armoire et son ventilateur."""
    from apps.assets.services import templates

    template = templates.create_template(
        organisation=org,
        asset_class=robot,
        code="ROB-KR210",
        name="Robot KUKA KR 210",
        machine_defaults={"installed_power_kw": "12.00"},
    )
    cabinet = templates.add_node(
        template, code_suffix="-AR01", name="Armoire", node_type="SUB_ASSEMBLY", sequence=2
    )
    templates.add_node(
        template,
        code_suffix="-M1",
        name="Moteur axe 1",
        node_type="COMPONENT",
        asset_class=motor,
        sequence=1,
    )
    templates.add_node(
        template,
        parent=cabinet,
        code_suffix="-AR01-M1",
        name="Ventilateur",
        node_type="COMPONENT",
        asset_class=motor,
        sequence=1,
    )
    return template


@pytest.fixture
def active(draft):
    from apps.assets.services import templates

    return templates.activate(draft)


# Articles du catalogue (lot 4.2) : un roulement, une graisse et un moteur de rechange.
@pytest.fixture
def catalogue(org):
    from apps.core.models import UnitOfMeasure
    from apps.inventory.services import categories, items

    pce = UnitOfMeasure.objects.get(organisation=org, code="pce")
    family = categories.create_category(
        organisation=org, code="MEC", name="Mécanique", technical_family="MECHANICAL"
    )
    sub = categories.create_category(organisation=org, parent=family, code="ROU", name="R")

    def make(name):
        return items.create_item(organisation=org, category=sub, stock_unit=pce, name=name)

    return {
        "bearing": make("Roulement 6205-2RS"),
        "grease": make("Graisse EP2"),
        "motor": make("Moteur 4 kW"),
        "seal": make("Joint 25x52x7"),
    }


@pytest.fixture
def pump_motor(machine, motor):
    return assets.create_asset(
        site=machine.site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=motor,
        code="PR-400-M1",
        name="Moteur de pompe",
    )
