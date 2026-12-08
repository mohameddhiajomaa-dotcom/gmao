"""Jeu de démonstration du lot 28 : historique hebdomadaire reconstitué de la santé."""

import pytest

from apps.assets.models import Asset
from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations
from apps.monitoring.models import AssetHealthSnapshot
from apps.monitoring.seed import seed_monitoring
from apps.monitoring.seed_health import WEEKS, seed_health
from apps.people.seed import seed_people

pytestmark = pytest.mark.django_db


def test_seed_health_twice():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_assets, seed_people, seed_monitoring):
        seeder(org)
    summary = seed_health(org)
    assert summary.startswith("santé : ")
    assert seed_health(org) == "santé : déjà en place"
    machine = Asset.objects.get(code="PR-400")
    days = list(AssetHealthSnapshot.objects.filter(asset=machine).values_list("day", flat=True))
    assert len(days) == WEEKS + 1
    assert len(set(days)) == len(days)
    latest = AssetHealthSnapshot.objects.filter(asset=machine).order_by("-day").first()
    assert latest.score <= 39  # vibration en alarme aujourd'hui
