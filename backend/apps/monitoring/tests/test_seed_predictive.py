"""Jeu de démonstration du lot 29.1 : dérive du compresseur CP-01, prédictions calculées."""

import pytest

from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations
from apps.monitoring.models import Measurement, MeasurementPoint, MlModel, Prediction
from apps.monitoring.seed import seed_monitoring
from apps.monitoring.seed_predictive import seed_predictive
from apps.people.seed import seed_people

pytestmark = pytest.mark.django_db


def test_seed_predictive_twice():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_assets, seed_people, seed_monitoring):
        seeder(org)
    compressor = MeasurementPoint.objects.get(asset__code="CP-01", code="TEMP-1")
    before = sum(compressor.measurements.values_list("value", flat=True))
    summary = seed_predictive(org)
    assert summary.startswith("prédictif : ")
    assert seed_predictive(org) == "prédictif : déjà en place"
    after = sum(compressor.measurements.values_list("value", flat=True))
    assert after > before  # dérive appliquée une seule fois (rejouable)
    assert sum(compressor.measurements.values_list("value", flat=True)) == after
    assert not Measurement.objects.filter(point=compressor, value__gt=105, status="NORMAL").exists()

    rul = Prediction.objects.get(point=compressor, model__model_type="RUL")
    assert rul.details["status"] == "ESTIMATED"
    assert 10 <= rul.rul_days <= 35
    vibration = MeasurementPoint.objects.get(asset__code="PR-400", code="VIB-1")
    assert (
        Prediction.objects.get(point=vibration, model__model_type="RUL").details["status"]
        == "REACHED"
    )
    forest = MlModel.objects.get(point=vibration, model_type="ISOLATION_FOREST")
    assert forest.metrics["status"] == "ANOMALY"
