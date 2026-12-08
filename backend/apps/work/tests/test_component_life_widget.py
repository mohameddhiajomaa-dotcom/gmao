"""Widget d'accueil « Composants en fin de vie » (lot 15, règle 19)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.widgets import ROLE_DEFAULTS
from apps.assets.models import Asset, Meter
from apps.assets.services import meters

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/component_life/"


@pytest.fixture
def worn(machine, component):
    Asset.objects.filter(pk=component.pk).update(
        expected_life_value=Decimal(1000), expected_life_unit="HOURS"
    )
    counter = meters.save_meter(
        Meter(asset=machine, code="H", name="Heures", meter_type="RUNNING_HOURS")
    )
    start = timezone.now() - timedelta(days=2)
    meters.add_reading(counter, value=Decimal(0), read_at=start)
    meters.add_reading(counter, value=Decimal(950), read_at=start + timedelta(days=1))
    return component


def test_widget_lists_worn_components(api_client, manager_user, worn):
    api_client.force_authenticate(manager_user)
    body = api_client.get(URL).json()
    assert body["total"] == 1
    item = body["items"][0]
    assert (item["kind"], item["code"], item["overdue"]) == ("asset", worn.code, True)
    assert "95 %" in item["detail"]


def test_widget_respects_the_site_filter(api_client, manager_user, worn, other_site):
    api_client.force_authenticate(manager_user)
    body = api_client.get(f"{URL}?site={other_site.pk}").json()
    assert body["total"] == 0


def test_role_defaults():
    assert "component_life" in ROLE_DEFAULTS["maintenance_manager"]
    assert "component_life" in ROLE_DEFAULTS["planner"]
