"""Jeu de démonstration du lot 27.2 : points, six mois de relevés, alertes actuelles."""

import pytest

from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations
from apps.monitoring.models import Measurement, MeasurementAlert, MeasurementPoint
from apps.monitoring.seed import seed_monitoring
from apps.people.seed import seed_people
from apps.work.models import WorkRequest

pytestmark = pytest.mark.django_db


def test_seed_monitoring_twice():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_assets, seed_people):
        seeder(org)
    summary = seed_monitoring(org)
    assert summary.startswith("surveillance : ")
    assert seed_monitoring(org) == "surveillance : déjà en place"
    assert MeasurementPoint.objects.count() >= 15
    assert Measurement.objects.count() > 10_000
    drifting = MeasurementPoint.objects.get(asset__code="PR-400", code="VIB-1")
    assert drifting.last_status == "ALARM"
    alert = MeasurementAlert.objects.get(point=drifting)
    assert alert.level == "ALARM" and alert.work_request is not None
    assert WorkRequest.objects.filter(source="SENSOR").count() == 1
    assert MeasurementAlert.objects.filter(level="WARNING").exists()
    # Historique écrit en masse : pas d'alerte sur les vieux relevés.
    assert MeasurementAlert.objects.count() <= 3
