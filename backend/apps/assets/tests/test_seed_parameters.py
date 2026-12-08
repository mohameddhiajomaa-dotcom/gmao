"""Jeu de démonstration du paramétrage machine (lot 18)."""

import pytest

from apps.assets.models import MachineParameter, ParameterChange, ParameterReading, Recipe
from apps.assets.seed import seed_assets
from apps.assets.seed_parameters import seed_parameters
from apps.core.seed import seed_core
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


def test_the_parameters_seed_is_idempotent():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_assets(org)
    summary = seed_parameters(org)
    assert seed_parameters(org) == summary
    parameters = MachineParameter.objects.filter(asset__site__organisation=org)
    assert parameters.filter(is_critical=True).exists()
    assert Recipe.objects.filter(asset__site__organisation=org, status="ACTIVE").count() == 2
    assert ParameterChange.objects.filter(status="PENDING_APPROVAL").count() == 1
    out = ParameterReading.objects.filter(status="OUT_OF_TOLERANCE")
    assert out.exists()
    assert summary.startswith("3 produits")
