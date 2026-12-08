"""Jeu de démonstration du lot 20.2 : réparations de rotables (en cours, en retard, closes)."""

import pytest

from apps.assets.seed import seed_assets, seed_bom, seed_templates
from apps.core.models import Site
from apps.core.seed import seed_core
from apps.inventory.models import ItemStock, SerialState, SerialUnit, Warehouse
from apps.inventory.seed import seed_items
from apps.inventory.seed_serials import seed_serials
from apps.inventory.services import serials
from apps.locations.seed import seed_locations
from apps.work.models import ComponentRepair
from apps.work.seed_repairs import seed_repairs

pytestmark = pytest.mark.django_db


def test_seed_repairs_covers_every_outcome_and_is_idempotent():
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
    seed_repairs(org)
    count = ComponentRepair.objects.count()
    assert seed_repairs(org) == "réparations : déjà présentes"
    assert ComponentRepair.objects.count() == count >= 4
    results = set(ComponentRepair.objects.exclude(result="").values_list("result", flat=True))
    assert {"REPAIRED", "SCRAPPED"} <= results
    open_sfx = ComponentRepair.objects.filter(status="IN_REPAIR", site__code="SFX")
    assert open_sfx.exists()
    assert SerialUnit.objects.filter(state=SerialState.SCRAPPED).exists()
    for line in ItemStock.objects.filter(item__tracking="SERIAL"):
        assert serials.in_stock_count(line.item, line.warehouse) == line.qty_on_hand
        assert (
            line.qty_in_repair
            == ComponentRepair.objects.filter(
                status="IN_REPAIR", warehouse=line.warehouse, serial_unit__item=line.item
            ).count()
        )
