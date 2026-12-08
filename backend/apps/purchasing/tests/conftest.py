from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.models import MountingHistory
from apps.assets.services import assets, classes
from apps.core.models import Company, CompanyContact, LookupValue, UnitOfMeasure
from apps.core.tests.factories import SiteFactory
from apps.inventory.models import SerialCondition, SerialState, Warehouse
from apps.inventory.services import categories, items, serials, stock, warehouses
from apps.purchasing.models import PurchaseRequest, SupplierItem
from apps.purchasing.services import conditions, orders
from apps.purchasing.services import requests as pr_services

D = Decimal


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def other_site(org):
    return SiteFactory(organisation=org, code="SOU")


@pytest.fixture
def store(site):
    return warehouses.save_warehouse(
        Warehouse(site=site, code="MAG-SFX", name="Magasin central", is_default=True), user=None
    )


@pytest.fixture
def pce(org):
    return UnitOfMeasure.objects.get(organisation=org, code="pce")


@pytest.fixture
def category(org):
    family = categories.create_category(
        organisation=org, code="MEC", name="Mécanique", technical_family="MECHANICAL"
    )
    return categories.create_category(
        organisation=org, parent=family, code="ROU", name="Roulements"
    )


@pytest.fixture
def make_item(org, category, pce):
    def make(name, cost="10.000", **fields):
        return items.create_item(
            organisation=org,
            category=category,
            stock_unit=pce,
            name=name,
            reference_cost=Decimal(cost),
            **fields,
        )

    return make


@pytest.fixture
def bearing(make_item):
    return make_item("Roulement 6205-2RS", "20.000")


@pytest.fixture
def make_supplier(org):
    def make(code, name, *, currency="TND", status="APPROVED", email="", days=(5, 2, 0)):
        company = Company.objects.create(
            organisation=org,
            code=code,
            name=name,
            types=["DISTRIBUTOR"],
            currency=currency,
            status=status,
            email=email,
            manufacturing_days=days[0],
            transport_days=days[1],
            customs_days=days[2],
        )
        company.refresh_from_db()
        return company

    return make


@pytest.fixture
def local(make_supplier):
    supplier = make_supplier("SOTUROUL", "Sotu Roulements", email="ventes@soturoul.tn")
    CompanyContact.objects.create(
        company=supplier, full_name="Salma Ben Ali", email="salma@soturoul.tn", is_primary=True
    )
    return supplier


@pytest.fixture
def importer(make_supplier):
    supplier = make_supplier(
        "SKF-EU", "SKF Europe", currency="EUR", email="orders@skf.example", days=(10, 7, 5)
    )
    # Fournisseur étranger : `is_import` est calculé par le service des tiers (pays ≠ Tunisie).
    Company.objects.filter(pk=supplier.pk).update(country="SE", is_import=True)
    supplier.refresh_from_db()
    return supplier


@pytest.fixture
def buyer(make_member):
    # Les conditions d'achat sont un référentiel de l'organisation : rôle sur tous les sites.
    return make_member("buyer")


@pytest.fixture
def storekeeper(make_member, site):
    return make_member("storekeeper", site)


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


@pytest.fixture
def leader(make_member, site):
    return make_member("team_leader", site)


@pytest.fixture
def make_approved(leader):
    def make(site, item, quantity="10", price="20"):
        request = pr_services.create_request(
            user=leader,
            site=site,
            lines=[{"item": item, "quantity": D(quantity), "estimated_unit_price": D(price)}],
        )
        PurchaseRequest.objects.filter(pk=request.pk).update(status="APPROVED")
        request.refresh_from_db()
        return request

    return make


@pytest.fixture
def condition(bearing, local):
    return conditions.save_supplier_item(
        SupplierItem(item=bearing, supplier=local, unit_price=D("18.5"), preference_rank=1),
        user=None,
    )


@pytest.fixture
def order(make_approved, site, bearing, local, buyer, condition, store):
    request = make_approved(site, bearing)
    return orders.from_request_lines(list(request.lines.all()), supplier=local, user=buyer)


@pytest.fixture
def sent_order(order, buyer):
    """BC envoyé (sans e-mail) : 10 roulements à 18,500 TND vers le magasin central."""
    return orders.send(order, user=buyer, notify_supplier=False)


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
    from apps.work.services import orders as wo_services

    corrective = LookupValue.objects.get(
        organisation=machine.site.organisation, domain="wo_type", code="CORR"
    )
    return wo_services.create_work_order(
        user=admin, title="Fuite", wo_type=corrective, asset=machine
    )


# Réparations de rotables (lot 20.2)


@pytest.fixture
def workshop(site):
    """Emplacement racine du site (cible de l'OT d'une unité jamais posée)."""
    from apps.locations import services as locations

    return locations.create_location(
        site=site, code="BAT-A", name="Bâtiment A", location_type="BUILDING"
    )


@pytest.fixture
def motor(make_item, store):
    item = make_item("Moteur 15 kW", "1800.000", is_repairable=True)
    items.update_item(item, tracking="SERIAL")
    stock.receive(item, store, D(2), D("1800"), user=None, serial_numbers=["N-1", "N-2"])
    return item


@pytest.fixture
def component(machine, motor):
    kind = classes.create_class(
        organisation=machine.site.organisation, kind="COMPONENT_TYPE", code="MOT", name="Moteur"
    )
    return assets.create_asset(
        site=machine.site,
        node_type="COMPONENT",
        parent=machine,
        asset_class=kind,
        code="PR-400-M1",
        name="Moteur principal",
    )


@pytest.fixture
def removed(motor, component, machine):
    """Unité déposée de la presse (dépose fermée), à réparer."""
    unit = serials.create_unit(
        motor,
        "OLD-1",
        state=SerialState.REMOVED,
        event_type="DECLARED",
        user=None,
        machine=machine,
        condition=SerialCondition.USED,
        usage_since_repair=D("4200"),
    )
    MountingHistory.objects.create(
        asset=component,
        machine=machine,
        item=motor,
        serial_unit=unit,
        mounted_at=timezone.now() - timedelta(days=400),
        removed_at=timezone.now() - timedelta(days=1),
    )
    return unit


@pytest.fixture
def repairer(make_supplier):
    return make_supplier("REBOB", "Rebobinage du Sud", email="atelier@rebob.example")
