"""Usage des composants et fin de vie (lot 15, D17, règle 19).

Un relevé d'un compteur de machine ajoute son delta à l'usage des composants de son arbre dont
l'unité de durée de vie correspond et qui n'ont pas leur propre compteur de ce type ; un relevé
d'un compteur de composant l'alimente lui-même. Au seuil (90 % par défaut) : une alerte par
montage aux responsables et aux planificateurs du site. Les unités sérialisées montées sur ces
composants cumulent le même delta (lot 20.1)."""

from datetime import datetime
from decimal import Decimal

from django.db.models import F
from django.utils.translation import gettext as _

DEFAULT_ALERT_PCT = 90
METER_LIFE_UNIT = {"RUNNING_HOURS": "HOURS", "CYCLES": "CYCLES"}


def alert_threshold(component) -> int:
    if component.life_alert_pct:
        return component.life_alert_pct
    settings = component.site.organisation.settings or {}
    value = settings.get("component_life_alert_pct")
    return int(value) if isinstance(value, int) and 1 <= value <= 100 else DEFAULT_ALERT_PCT


def life_ratio(component) -> Decimal | None:
    """Usage / durée de vie prévue (0,93 = 93 %), ou None sans durée de vie."""
    life = component.expected_life_value
    if not life:
        return None
    return (Decimal(component.usage_since_install or 0) / Decimal(life)).quantize(Decimal("0.001"))


def _targets(meter):
    from apps.assets.models import Asset, AssetStatus

    life_unit = METER_LIFE_UNIT.get(meter.meter_type)
    if life_unit is None:
        return Asset.objects.none()
    asset = meter.asset
    alive = Asset.objects.filter(expected_life_unit=life_unit, node_type="COMPONENT").exclude(
        status=AssetStatus.DECOMMISSIONED
    )
    if asset.node_type == "COMPONENT":
        return alive.filter(pk=asset.pk)
    with_own_meter = meter.__class__.objects.filter(
        asset__path__startswith=asset.path, meter_type=meter.meter_type
    ).exclude(asset=asset)
    return (
        alive.filter(path__startswith=asset.path)
        .exclude(pk=asset.pk)
        .exclude(pk__in=with_own_meter.values("asset_id"))
    )


def check_threshold(component, at: datetime) -> None:
    """Règle 19 : alerte une fois par montage quand l'usage atteint le seuil."""
    if component.life_alert_sent_at is not None or not component.expected_life_value:
        return
    ratio = life_ratio(component)
    if ratio is not None and ratio * 100 >= alert_threshold(component):
        _alert(component, ratio, at)


def apply_delta(meter, delta: Decimal, *, at: datetime) -> None:
    from apps.assets.models import Asset, MountingHistory
    from apps.inventory.models import SerialUnit

    targets = _targets(meter)
    ids = list(targets.values_list("pk", flat=True))
    if not ids:
        return
    Asset.objects.filter(pk__in=ids).update(usage_since_install=F("usage_since_install") + delta)
    # Lot 20.1 (E74) : les unités sérialisées montées cumulent aussi l'usage.
    mounted = MountingHistory.objects.filter(
        asset_id__in=ids, removed_at__isnull=True, serial_unit__isnull=False
    ).values("serial_unit_id")
    SerialUnit.objects.filter(pk__in=mounted).update(
        cumulative_usage=F("cumulative_usage") + delta,
        usage_since_repair=F("usage_since_repair") + delta,
    )
    for component in Asset.objects.filter(
        pk__in=ids, life_alert_sent_at__isnull=True, expected_life_value__isnull=False
    ).select_related("site__organisation"):
        check_threshold(component, at)


def _alert(component, ratio: Decimal, at: datetime) -> None:
    from apps.assets.models import Asset
    from apps.core.models import EventType
    from apps.core.rbac import users_with_perm
    from apps.core.services.notifications import notify

    site = component.site
    recipients = set(users_with_perm("work.approve_workorder", site.pk, site.organisation_id))
    recipients |= set(users_with_perm("work.plan_workorder", site.pk, site.organisation_id))
    notify(
        recipients,
        EventType.COMPONENT_LIFE,
        title=_("%(code)s : %(pct)s %% de sa durée de vie")
        % {"code": component.code, "pct": int(ratio * 100)},
        body=component.name,
        link=f"/assets/{component.pk}",
    )
    Asset.objects.filter(pk=component.pk).update(life_alert_sent_at=at)
