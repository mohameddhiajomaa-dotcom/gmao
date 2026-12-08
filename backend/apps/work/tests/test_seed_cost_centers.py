"""Jeu de démonstration du bloc 3.3 : centre de coût des machines, recopié sur leurs OT."""

import pytest

from apps.assets.models import Asset, NodeType
from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.work.models import WorkOrder
from apps.work.seed import seed_work
from apps.work.seed_cost_centers import seed_cost_centers

pytestmark = pytest.mark.django_db


def test_the_cost_center_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    summary = seed_cost_centers(org)
    assert seed_cost_centers(org) == summary
    machines = Asset.objects.filter(site__organisation=org, node_type=NodeType.MACHINE)
    assert not machines.filter(cost_center__isnull=True).exists()
    compressor = machines.filter(asset_class__code="CMP").first()
    assert compressor.cost_center.code == "CC-UTIL"
    assert compressor.cost_center.site_id == compressor.site_id
    orders = WorkOrder.objects.filter(organisation=org, asset__isnull=False)
    assert orders.exists() and not orders.filter(cost_center__isnull=True).exists()
