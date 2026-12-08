"""Jeu de démonstration des compteurs et de la durée de vie des composants (lot 15)."""

import pytest
from django.core import mail

from apps.assets.models import Asset, Meter, MeterReading
from apps.assets.seed import seed_assets, seed_bom
from apps.assets.seed_meters import seed_meters
from apps.assets.services import usage
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


def test_the_meters_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom):
        seeder(org)
    mail.outbox.clear()
    summary = seed_meters(org)
    assert seed_meters(org) == summary
    assert summary.startswith("compteurs : ")
    machines = Asset.objects.filter(site__organisation=org, node_type="MACHINE")
    assert Meter.objects.filter(asset__in=machines, meter_type="RUNNING_HOURS").count() == (
        machines.exclude(status="DECOMMISSIONED").count()
    )
    assert MeterReading.objects.filter(meter__asset__site__organisation=org).count() > 1000
    components = Asset.objects.filter(
        site__organisation=org, node_type="COMPONENT", expected_life_value__isnull=False
    )
    ratios = [usage.life_ratio(component) for component in components]
    assert sum(1 for ratio in ratios if ratio >= 0.9) >= 3
    assert sum(1 for ratio in ratios if 0.75 <= ratio < 0.9) >= 3
    assert mail.outbox == []
