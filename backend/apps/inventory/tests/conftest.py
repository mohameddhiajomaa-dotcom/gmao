import pytest

from apps.core.models import UnitOfMeasure
from apps.inventory.services import categories


@pytest.fixture
def mechanical(org):
    return categories.create_category(
        organisation=org, code="MEC", name="Mécanique", technical_family="MECHANICAL"
    )


@pytest.fixture
def bearings(mechanical):
    sub = categories.create_category(
        organisation=mechanical.organisation, parent=mechanical, code="ROU", name="Roulements"
    )
    sub.attributes.create(code="ref", label="Référence", data_type="TEXT", rank=1)
    sub.attributes.create(code="d", label="d (mm)", data_type="NUMBER", rank=2)
    sub.attributes.create(code="D", label="D (mm)", data_type="NUMBER", rank=3)
    sub.attributes.create(code="B", label="B (mm)", data_type="NUMBER", rank=4)
    # Le gabarit ne cite que des attributs existants : il vient après eux.
    return categories.update_category(
        sub, designation_template="Roulement à billes {ref} {d}x{D}x{B}"
    )


@pytest.fixture
def belts(mechanical):
    sub = categories.create_category(
        organisation=mechanical.organisation,
        parent=mechanical,
        code="COU",
        name="Courroie trapézoïdale",
    )
    sub.attributes.create(
        code="profile", label="Profil", data_type="TEXT", rank=1, in_designation=True
    )
    sub.attributes.create(
        code="length", label="Longueur (mm)", data_type="NUMBER", rank=2, in_designation=True
    )
    sub.attributes.create(code="teeth", label="Dentée", data_type="BOOL", rank=3)
    return sub


@pytest.fixture
def pce(org):
    return UnitOfMeasure.objects.get(organisation=org, code="pce")


@pytest.fixture
def box(org):
    return UnitOfMeasure.objects.get(organisation=org, code="boîte")


BEARING_6205 = {"ref": "6205-2RS", "d": 25, "D": 52, "B": 15}


# Stock (lot 8)


@pytest.fixture
def site(org):
    from apps.core.tests.factories import SiteFactory

    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def store(site):
    from apps.inventory.models import Warehouse
    from apps.inventory.services import warehouses

    return warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-SFX", name="Magasin central", is_default=True), user=None
    )


@pytest.fixture
def annex(site):
    from apps.inventory.models import Warehouse
    from apps.inventory.services import warehouses

    return warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-ELE", name="Atelier électrique"), user=None
    )


@pytest.fixture
def bearing(org, bearings, pce):
    from decimal import Decimal

    from apps.inventory.services import items

    return items.create_item(
        organisation=org,
        category=bearings,
        stock_unit=pce,
        attributes=BEARING_6205,
        reference_cost=Decimal("5.000"),
    )


@pytest.fixture
def grease(org, mechanical, pce):
    from decimal import Decimal

    from apps.inventory.services import categories, items

    lubricants = categories.create_category(
        organisation=org, parent=mechanical, code="GRA", name="Graisses"
    )
    return items.create_item(
        organisation=org,
        category=lubricants,
        stock_unit=pce,
        name="Graisse lithium EP2",
        tracking="LOT",
        has_expiry=True,
        shelf_life_days=365,
        reference_cost=Decimal("12.000"),
    )


@pytest.fixture
def cost_center(site):
    from apps.core.models import CostCenter

    return CostCenter.objects.create(site=site, code="CC-ENT", name="Entretien général")


@pytest.fixture
def scrap_reason(org):
    from apps.core.models import LookupValue

    return LookupValue.objects.get(organisation=org, domain="scrap_reason", code="HORS_USAGE")


@pytest.fixture
def machine(site):
    from apps.assets.services import assets, classes

    family = classes.create_class(
        organisation=site.organisation, kind="MACHINE_FAMILY", code="PRS", name="Presse"
    )
    return assets.create_asset(
        site=site, node_type="MACHINE", asset_class=family, code="PR-400", name="Presse 400 t"
    )


@pytest.fixture
def work_order(admin, machine):
    from apps.core.models import LookupValue
    from apps.work.services import orders

    corrective = LookupValue.objects.get(
        organisation=machine.site.organisation, domain="wo_type", code="CORR"
    )
    return orders.create_work_order(user=admin, title="Fuite", wo_type=corrective, asset=machine)


# Unités sérialisées (lot 20.1)


@pytest.fixture
def motor(org, mechanical, pce):
    """Moteur réparable suivi par n° de série."""
    from decimal import Decimal

    from apps.inventory.services import categories, items

    motors = categories.create_category(
        organisation=org, parent=mechanical, code="MOT", name="Moteurs"
    )
    return items.create_item(
        organisation=org,
        category=motors,
        stock_unit=pce,
        name="Moteur asynchrone 15 kW",
        tracking="SERIAL",
        is_repairable=True,
        reference_cost=Decimal("1750.000"),
    )
