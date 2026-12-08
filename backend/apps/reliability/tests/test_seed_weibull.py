"""Jeu de démonstration du lot 29.2 : analyses de Weibull des machines qui ont le plus de pannes."""

import pytest

from apps.assets.models import Asset
from apps.assets.services import assets
from apps.reliability.models import WeibullAnalysis
from apps.reliability.seed_weibull import seed_weibull
from apps.reliability.tests.test_weibull import failure, history_from

pytestmark = pytest.mark.django_db


def test_seed_weibull_twice(org, machine, line, press, make_wo):
    Asset.objects.filter(pk=machine.pk).update(code="PR-250")
    machine.refresh_from_db()
    history_from(make_wo, 900)
    day = 880
    for gap in (95, 105, 100, 98, 102, 100, 97, 103):
        day -= gap
        failure(make_wo, org, day)
    scarce = assets.create_asset(
        site=machine.site,
        node_type="MACHINE",
        location=line,
        asset_class=press,
        code="RS-03",
        name="Robot",
    )
    failure(make_wo, org, 50, asset=scarce)  # une seule panne : analyse impossible, ignorée
    summary = seed_weibull(org)
    assert summary.startswith("Weibull : 1 analyse")
    assert seed_weibull(org) == "Weibull : déjà en place"
    [analysis] = WeibullAnalysis.objects.all()
    assert analysis.asset == machine
    assert analysis.interpretation == "WEAR_OUT"
