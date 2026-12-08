"""Jeu de démonstration du lot 26.4 : du travail pour l'application terrain du technicien."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.seed import seed_assets
from apps.core.models import Site, User
from apps.core.seed import seed_core
from apps.inventory.models import Item, Warehouse
from apps.inventory.seed import seed_items
from apps.inventory.services import stock, warehouses
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people
from apps.work.seed import seed_work
from apps.work.seed_terrain import seed_terrain
from apps.work.services import mobile_bootstrap

pytestmark = pytest.mark.django_db


def test_technician_has_work_for_today_and_this_week():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_assets, seed_people, seed_items, seed_work):
        seeder(org)
    sfx = Site.objects.get(organisation=org, code="SFX")
    store = warehouses.default_warehouse(sfx) or warehouses.save_warehouse(
        Warehouse(site=sfx, code="MAG-SFX", name="Magasin central", is_default=True), user=None
    )
    joint = Item.objects.filter(organisation=org, name__startswith="Joint").order_by("code")[0]
    stock.receive(joint, store, Decimal(10), Decimal("4.5"), user=None)

    summary = seed_terrain(org)
    assert summary.startswith("application terrain : ")
    assert seed_terrain(org) == "application terrain : déjà en place"

    technician = User.objects.get(email="technicien@demo.gmao")
    snapshot = mobile_bootstrap.snapshot(technician)
    horizon = timezone.now() + timedelta(days=8)
    planned = [
        wo
        for wo in snapshot["work_orders"]
        if wo["planned_start"] is not None and wo["planned_start"] < horizon
    ]
    assert len(planned) >= 3
    assert all(wo["can_start"] for wo in planned)
    assert any(wo["requires_loto"] and len(wo["loto_steps"]) == 2 for wo in planned)
    assert any(
        part["stocked"] and part["available"] >= part["quantity_planned"]
        for wo in planned
        for part in wo["parts"]
    )
    assert any(task["result_type"] == "MEASURE" for wo in planned for task in wo["tasks"])
    today = timezone.localdate()
    assert any(wo["planned_start"].astimezone().date() == today for wo in planned)
