"""Jeu de démonstration du lot 20.1 : rotables (articles sérialisés, unités montées, entrées)."""

import pytest

from apps.assets.models import MountingHistory
from apps.assets.seed import seed_assets, seed_bom, seed_templates
from apps.core.models import Site
from apps.core.seed import seed_core
from apps.inventory.models import ItemStock, SerialState, SerialUnit, Tracking, Warehouse
from apps.inventory.seed import seed_items
from apps.inventory.seed_serials import SERIAL_ITEMS, seed_serials
from apps.inventory.services import serials
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


def test_seed_serials_invariant_and_idempotent():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_assets(org)
    seed_items(org)
    seed_templates(org)
    seed_bom(org)
    for code, site in (("MAG-SFX", "SFX"), ("MAG-SOU", "SOU")):
        Warehouse.objects.create(
            site=Site.objects.get(organisation=org, code=site),
            code=code,
            name=code,
            is_default=True,
        )
    seed_serials(org)
    counts = (SerialUnit.objects.count(), MountingHistory.objects.count())
    seed_serials(org)
    assert (SerialUnit.objects.count(), MountingHistory.objects.count()) == counts
    codes = [code for code, _prefix in SERIAL_ITEMS]
    from apps.inventory.models import Item

    tracked = Item.objects.filter(organisation=org, code__in=codes, tracking=Tracking.SERIAL)
    assert tracked.count() == len(codes)
    mounted = SerialUnit.objects.filter(state=SerialState.MOUNTED)
    assert mounted.count() >= 30
    for unit in mounted:
        open_mounting = unit.mountings.get(removed_at__isnull=True)
        assert open_mounting.asset.spare_item_id == unit.item_id
        assert unit.cumulative_usage >= unit.usage_since_repair
    assert SerialUnit.objects.filter(state=SerialState.IN_STOCK).count() == 3
    for line in ItemStock.objects.filter(item__in=tracked):
        assert serials.in_stock_count(line.item, line.warehouse) == line.qty_on_hand
