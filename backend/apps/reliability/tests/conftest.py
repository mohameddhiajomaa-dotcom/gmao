"""Fixtures de la fiabilité (lot 22) : reprend celles des OT (site, machines, personnel)."""

import pytest

from apps.reliability.models import Fmea, FmeaLine
from apps.work.models import FailureCode
from apps.work.tests.conftest import *  # noqa: F403


@pytest.fixture
def leak(org):
    """Mode de défaillance (niveau Problème) sous une classe « Mécanique »."""
    mechanical = FailureCode.objects.create(
        organisation=org, level="CLASS", code="T-MEC", label_fr="Mécanique (test)"
    )
    return FailureCode.objects.create(
        organisation=org, parent=mechanical, level="PROBLEM", code="T-FUI", label_fr="Fuite"
    )


@pytest.fixture
def methods(make_member):
    """Méthodes / planificateur : tout sur la fiabilité, sur tous les sites."""
    return make_member("planner")


@pytest.fixture
def make_fmea(org):
    def make(*, asset=None, asset_class=None, status="DRAFT", revision=1, code="AMDEC-00001"):
        return Fmea.objects.create(
            organisation=org,
            site=asset.site if asset is not None else None,
            asset=asset,
            asset_class=asset_class,
            code=code,
            title="AMDEC",
            status=status,
            revision=revision,
        )

    return make


@pytest.fixture
def rated_line():
    def make(fmea, g=2, f=3, d=4, **fields):
        return FmeaLine.objects.create(
            fmea=fmea,
            sequence=fields.pop("sequence", 1),
            function="Entraîner la presse",
            failure_mode="Échauffement",
            severity=g,
            occurrence=f,
            detection=d,
            criticality=g * f * d,
            **fields,
        )

    return make
