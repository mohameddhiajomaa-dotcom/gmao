"""Unité sérialisée déjà montée sur un composant (lot 20.1, E74) : reprise de l'existant.

« Déclarer l'unité montée » crée l'unité (état « montée ») et la relie à la pose en cours du
composant (créée au besoin, comme au premier remplacement du lot 12.1). L'usage du composant
devient l'usage de l'unité depuis sa dernière réparation (règle 19)."""

from datetime import datetime, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import Asset, AssetStatus, MountingHistory, NodeType
from apps.assets.services import usage
from apps.assets.services.assets import root_machine

LIFE_UNITS = ("HOURS", "CYCLES")


def mounted_unit(component):
    """Unité de la pose en cours du composant, ou None."""
    mounting = (
        MountingHistory.objects.filter(asset=component, removed_at__isnull=True)
        .select_related("serial_unit")
        .first()
    )
    return mounting.serial_unit if mounting is not None else None


@transaction.atomic
def declare(
    component: Asset,
    *,
    user,
    serial_number: str,
    condition: str = "USED",
    cumulative_usage=Decimal(0),
    usage_since_repair=None,
):
    from apps.inventory.models import SerialCondition, SerialEventType, SerialState, SerialUnit
    from apps.inventory.services import serials

    component = (
        Asset.objects.select_for_update(of=("self",))
        .select_related("spare_item")
        .get(pk=component.pk)
    )
    item = component.spare_item
    if (
        component.node_type != NodeType.COMPONENT
        or component.deleted_at is not None
        or component.status == AssetStatus.DECOMMISSIONED
    ):
        raise ValidationError({"component": [_("Choisissez un composant en service.")]})
    if not serials.is_serial(item):
        raise ValidationError(
            {
                "serial_number": [
                    _("La pièce de remplacement de ce composant n'est pas suivie par n° de série.")
                ]
            }
        )
    if condition not in SerialCondition.values:
        raise ValidationError({"condition": [_("État d'usage inconnu.")]})
    current = (
        MountingHistory.objects.select_for_update()
        .filter(asset=component, removed_at__isnull=True)
        .first()
    )
    if current is not None and current.serial_unit_id is not None:
        raise ValidationError(
            {"serial_number": [_("Une unité est déjà déclarée montée sur ce composant.")]}
        )
    numbers = serials.normalize([serial_number], field="serial_number")
    if len(numbers) != 1:
        raise ValidationError({"serial_number": [_("Saisissez le n° de série.")]})
    number = numbers[0]
    if SerialUnit.objects.filter(item=item, serial_number=number).exists():
        raise ValidationError({"serial_number": [_("N° déjà connu pour cet article.")]})
    since_repair = Decimal(
        component.usage_since_install if usage_since_repair is None else usage_since_repair
    )
    cumulative = max(Decimal(cumulative_usage or 0), since_repair)
    if since_repair < 0:
        raise ValidationError({"usage_since_repair": [_("Usage positif attendu.")]})
    machine = root_machine(component)
    now = timezone.now()
    unit = serials.create_unit(
        item,
        number,
        state=SerialState.MOUNTED,
        event_type=SerialEventType.DECLARED,
        user=user,
        at=now,
        condition=condition,
        machine=machine,
        component=component,
        cumulative_usage=cumulative,
        usage_since_repair=since_repair,
        usage_unit=component.expected_life_unit
        if component.expected_life_unit in LIFE_UNITS
        else "",
    )
    if current is None:
        start = component.installed_on
        current = MountingHistory(
            asset=component,
            machine=machine,
            item=item,
            mounted_at=None
            if start is None
            else datetime.combine(start, time.min, tzinfo=timezone.get_current_timezone()),
            created_by=user,
        )
    current.serial_unit = unit
    current.usage_at_mount = current.usage_at_mount or Decimal(0)
    current.updated_by = user
    current.save()
    component.usage_since_install = since_repair
    component.updated_by = user
    component.save(update_fields=["usage_since_install", "updated_by", "updated_at"])
    usage.check_threshold(component, now)
    return unit
