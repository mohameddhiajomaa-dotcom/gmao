"""Usage des composants (D17) et règle 19 : alerte quand l'usage cumulé atteint le seuil de la
durée de vie prévue (90 % par défaut, paramétrable)."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, Meter, MountingHistory
from apps.assets.services import meters
from apps.core.models import EventType, Notification
from apps.work.services import components

pytestmark = pytest.mark.django_db


def meter(asset, code="H", meter_type="RUNNING_HOURS"):
    return meters.save_meter(Meter(asset=asset, code=code, name=code, meter_type=meter_type))


def life(component, value="1000", unit="HOURS", pct=None):
    Asset.objects.filter(pk=component.pk).update(
        expected_life_value=Decimal(value), expected_life_unit=unit, life_alert_pct=pct
    )
    component.refresh_from_db()
    return component


def readings(counter, *values):
    start = timezone.now() - timedelta(days=len(values))
    for index, value in enumerate(values):
        meters.add_reading(counter, value=Decimal(value), read_at=start + timedelta(days=index))


def usage(component):
    component.refresh_from_db()
    return component.usage_since_install


def alerts(user=None):
    rows = Notification.objects.filter(event_type=EventType.COMPONENT_LIFE)
    return rows.filter(recipient=user) if user else rows


def test_machine_hours_feed_component_usage(machine, component):
    life(component)
    readings(meter(machine), 100, 250, 400)
    assert usage(component) == Decimal(300)


def test_unit_must_match(machine, component):
    life(component, unit="CYCLES")
    readings(meter(machine), 100, 400)
    assert usage(component) == Decimal(0)


def test_component_meter_takes_precedence(machine, component):
    life(component)
    own = meter(component, code="HC")
    readings(meter(machine), 100, 400)
    assert usage(component) == Decimal(0)
    readings(own, 10, 60)
    assert usage(component) == Decimal(50)


def test_decommissioned_component_stops_counting(machine, component):
    life(component)
    counter = meter(machine)
    readings(counter, 100, 200)
    Asset.objects.filter(pk=component.pk).update(status=AssetStatus.DECOMMISSIONED)
    meters.add_reading(counter, value=Decimal(500))
    assert usage(component) == Decimal(100)


def test_rule_19_alert_once_per_mounting(machine, component, manager_user, planner_user):
    life(component)
    counter = meter(machine)
    readings(counter, 0, 850)
    assert not alerts().exists()
    meters.add_reading(counter, value=Decimal(910))
    assert alerts(manager_user).count() == 1
    assert alerts(planner_user).count() == 1
    assert "91 %" in alerts(manager_user).first().title
    meters.add_reading(counter, value=Decimal(990))
    assert alerts(manager_user).count() == 1


def test_rule_19_threshold_from_component_then_organisation(org, machine, component, manager_user):
    life(component, pct=50)
    counter = meter(machine)
    readings(counter, 0, 520)
    assert alerts(manager_user).count() == 1
    Asset.objects.filter(pk=component.pk).update(life_alert_pct=None, life_alert_sent_at=None)
    org.settings = {**(org.settings or {}), "component_life_alert_pct": 60}
    org.save()
    meters.add_reading(counter, value=Decimal(610))
    assert alerts(manager_user).count() == 2


def test_replacement_resets_usage_and_fills_the_history(
    machine, fitted, in_stock, running, breakage, manager_user
):
    life(fitted)
    counter = meter(machine)
    readings(counter, 1000, 1950)
    assert alerts().exists()
    components.replace_component(
        running, user=manager_user, component=fitted, removal_reason=breakage
    )
    fitted.refresh_from_db()
    assert (fitted.usage_since_install, fitted.life_alert_sent_at) == (Decimal(0), None)
    removed = MountingHistory.objects.get(asset=fitted, removed_at__isnull=False)
    mounted = MountingHistory.objects.get(asset=fitted, removed_at__isnull=True)
    assert (removed.usage, removed.meter_at_removal) == (Decimal(950), Decimal(1950))
    assert mounted.meter_at_mount == Decimal(1950)
    meters.add_reading(counter, value=Decimal(2900))
    assert (
        alerts().filter(link__endswith=str(fitted.pk)).count()
        == 2 * alerts().filter(link__endswith=str(fitted.pk)).values("recipient").distinct().count()
    )
