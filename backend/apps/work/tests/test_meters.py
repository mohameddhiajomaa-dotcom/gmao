"""Compteurs et relevés (lot 15, SPEC 2.4)."""

from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.assets.models import Meter
from apps.assets.services import meters

pytestmark = pytest.mark.django_db
TUNIS = ZoneInfo("Africa/Tunis")


@pytest.fixture
def hours(machine):
    return meters.save_meter(
        Meter(
            asset=machine, code="H", name="Heures de marche", meter_type="RUNNING_HOURS", unit="h"
        )
    )


def ago(days: int) -> datetime:
    return timezone.now() - timedelta(days=days)


def test_reading_accumulates_and_updates_the_meter(hours):
    meters.add_reading(hours, value=Decimal(1000), read_at=ago(10))
    reading = meters.add_reading(hours, value=Decimal(1160), read_at=ago(2))
    hours.refresh_from_db()
    assert reading.delta == Decimal(160)
    assert hours.current_value == Decimal(1160)
    assert hours.last_reading_at == reading.read_at


def test_lower_value_needs_a_reset(hours):
    meters.add_reading(hours, value=Decimal(500), read_at=ago(5))
    with pytest.raises(ValidationError) as error:
        meters.add_reading(hours, value=Decimal(400), read_at=ago(1))
    assert "value" in error.value.message_dict


def test_reset_counts_the_new_value_as_delta(hours):
    meters.add_reading(hours, value=Decimal(500), read_at=ago(5))
    reading = meters.add_reading(hours, value=Decimal(12), read_at=ago(1), is_reset=True)
    assert reading.delta == Decimal(12)
    hours.refresh_from_db()
    assert hours.current_value == Decimal(12)


def test_reading_cannot_be_backdated_or_in_the_future(hours):
    meters.add_reading(hours, value=Decimal(500), read_at=ago(5))
    with pytest.raises(ValidationError) as error:
        meters.add_reading(hours, value=Decimal(600), read_at=ago(6))
    assert "read_at" in error.value.message_dict
    with pytest.raises(ValidationError):
        meters.add_reading(hours, value=Decimal(600), read_at=timezone.now() + timedelta(days=1))


def test_average_daily_usage_over_90_days(hours):
    meters.add_reading(hours, value=Decimal(0), read_at=ago(200))
    meters.add_reading(hours, value=Decimal(1000), read_at=ago(80))
    meters.add_reading(hours, value=Decimal(1800), read_at=ago(0))
    hours.refresh_from_db()
    assert hours.avg_daily_usage == Decimal("10.0")  # 800 h sur les 80 derniers jours relevés


def test_meter_code_unique_on_its_node(machine, hours):
    with pytest.raises(ValidationError) as error:
        meters.save_meter(Meter(asset=machine, code="h", name="Doublon", meter_type="CYCLES"))
    assert "code" in error.value.message_dict
