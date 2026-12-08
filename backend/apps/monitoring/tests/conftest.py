"""Fixtures de la surveillance (lot 27) : reprend celles des OT (sites, machines, personnel)."""

from decimal import Decimal

import pytest

from apps.core.models import LookupValue, UnitOfMeasure
from apps.work.tests.conftest import *  # noqa: F403


@pytest.fixture
def vibration(org):
    return LookupValue.objects.get(organisation=org, domain="measure_type", code="VIB")


@pytest.fixture
def mm_s(org):
    return UnitOfMeasure.objects.get_or_create(
        organisation=org, code="mm/s", defaults={"label": "Millimètre par seconde"}
    )[0]


@pytest.fixture
def make_point(machine, vibration, mm_s, manager_user):
    from apps.monitoring.models import MeasurementPoint
    from apps.monitoring.services import points

    def make(code="VIB-1", asset=None, **fields):
        asset = asset or machine
        defaults = {
            "name": "Vibration palier moteur",
            "measure_type": vibration,
            "unit": mm_s,
            "warning_high": Decimal("4.5"),
            "alarm_high": Decimal("7.1"),
        }
        defaults.update(fields)
        return points.save_point(
            MeasurementPoint(asset=asset, code=code, **defaults), user=manager_user
        )

    return make
