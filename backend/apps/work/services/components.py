"""Remplacement d'un composant via un OT (SPEC 3.4, règle 5, lots 12.1 et 20.1).

Une seule transaction : sortie du stock de la nouvelle pièce (règle 8, par la pièce d'OT),
dépose de l'ancienne avec son motif, pose de la nouvelle, date de montage du composant. Si le
stock ne sert pas toute la quantité, rien n'est écrit.

Pièce sérialisée (lot 20.1, E74) : on pose une unité précise (en stock dans le magasin choisi) ;
l'unité déposée (connue, ou déclarée par son n°) part à réparer, en stock (au CUMP, sans crédit
pour l'OT) ou au rebut. L'usage du composant repart de l'usage de l'unité depuis sa dernière
réparation."""

from datetime import datetime, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import (
    Asset,
    AssetStatus,
    MountingHistory,
    NodeType,
    RemovalDestination,
)
from apps.assets.services import meters, usage
from apps.assets.services.assets import root_machine
from apps.core.models import LookupValue
from apps.inventory.models import (
    SerialCondition,
    SerialEventType,
    SerialState,
    SerialUnit,
    Warehouse,
)
from apps.inventory.services import serials, stock
from apps.work.models import BaseState, WorkOrder, WorkOrderPart
from apps.work.services import parts_stock, resources

REMOVAL_REASON = "removal_reason"
LIFE_UNITS = ("HOURS", "CYCLES")


def _tree(work_order: WorkOrder):
    """Composants vivants de l'arbre de la machine (ou du composant) de l'OT."""
    if work_order.asset_id is None:
        return Asset.objects.none()
    return Asset.objects.filter(
        site_id=work_order.site_id,
        path__startswith=work_order.asset.path,
        node_type=NodeType.COMPONENT,
        deleted_at__isnull=True,
    ).exclude(status=AssetStatus.DECOMMISSIONED)


def replaceable_components(work_order: WorkOrder) -> list[Asset]:
    return list(_tree(work_order).select_related("spare_item").order_by("path"))


def _check(work_order, component, removal_reason, item, quantity) -> None:
    errors: dict[str, list[str]] = {}
    if work_order.base_state != BaseState.IN_PROGRESS:
        errors["work_order"] = [_("Démarrez l'OT pour remplacer un composant.")]
    if not _tree(work_order).filter(pk=component.pk).exists():
        errors["component"] = [_("Choisissez un composant de la machine de l'OT.")]
    organisation_id = work_order.organisation_id
    if (
        removal_reason is None
        or removal_reason.domain != REMOVAL_REASON
        or removal_reason.organisation_id != organisation_id
        or not removal_reason.is_active
        or removal_reason.deleted_at is not None
    ):
        errors["removal_reason"] = [_("Choisissez un motif de dépose.")]
    if item is None:
        errors["item"] = [_("Choisissez la pièce à poser.")]
    elif item.organisation_id != organisation_id:
        errors["item"] = [_("Article inconnu.")]
    if quantity is None or quantity <= 0:
        errors["quantity"] = [_("La quantité doit être positive.")]
    if errors:
        raise ValidationError(errors)


def _part_for(work_order, item, warehouse, quantity, *, user) -> WorkOrderPart:
    """Ligne de pièce de l'OT pour cet article (la prévue s'il y en a une), sinon une nouvelle."""
    part = (
        WorkOrderPart.objects.filter(work_order=work_order, item=item)
        .select_related("item", "warehouse", "work_order")
        .order_by("created_at")
        .first()
    )
    if part is not None:
        return part
    return resources.save_part(
        WorkOrderPart(
            work_order=work_order, item=item, warehouse=warehouse, quantity_planned=quantity
        ),
        user=user,
    )


def _consume(
    work_order, item, warehouse, quantity, *, user, serial_unit=None, mount_on=None
) -> WorkOrderPart:
    part = _part_for(work_order, item, warehouse, quantity, user=user)
    if parts_stock.is_stocked(part):
        try:
            result = parts_stock.issue_part(
                part,
                user=user,
                quantity=quantity,
                warehouse=warehouse,
                serial_units=[serial_unit] if serial_unit is not None else None,
                mount_on=mount_on,
            )
        except ValidationError as error:  # l'unité choisie n'est pas dans ce magasin
            if hasattr(error, "message_dict") and "serial_units" in error.message_dict:
                raise ValidationError(
                    {"serial_unit": error.message_dict["serial_units"]}
                ) from error
            raise
        if result.shortfall > 0:
            raise ValidationError(
                {
                    "quantity": [
                        _("Stock insuffisant : %(available)s disponible(s) pour %(wanted)s.")
                        % {
                            "available": f"{result.served.normalize():f}",
                            "wanted": f"{quantity.normalize():f}",
                        }
                    ]
                }
            )
    else:  # article non stocké : quantité déclarée au coût de référence
        part.quantity_used += quantity
        part = resources.save_part(part, user=user)
    part.refresh_from_db()
    return part


def _start_of(day, tz) -> datetime | None:
    return None if day is None else datetime.combine(day, time.min, tzinfo=tz)


def _check_serials(item, serial_unit, quantity, removed_item, old_unit, number, destination):
    """Pièce posée sérialisée : une unité, quantité 1. Pièce déposée sérialisée : une
    destination, et un n° si elle part en stock ou en réparation sans unité connue."""
    errors: dict[str, list[str]] = {}
    if serials.is_serial(item):
        if serial_unit is None:
            errors["serial_unit"] = [_("Choisissez l'unité à poser (n° de série).")]
        if quantity != 1:
            errors["quantity"] = [_("Une unité sérialisée se pose à l'unité.")]
    elif serial_unit is not None:
        errors["serial_unit"] = [_("Cette pièce n'est pas suivie par n° de série.")]
    removed_is_serial = old_unit is not None or serials.is_serial(removed_item)
    if destination and destination not in RemovalDestination.values:
        errors["removed_unit_destination"] = [_("Destination inconnue.")]
    elif removed_is_serial:
        if not destination:
            errors["removed_unit_destination"] = [
                _("Choisissez la destination de l'unité déposée.")
            ]
        elif destination != RemovalDestination.SCRAP and old_unit is None and not (number or ""):
            errors["removed_serial_number"] = [_("Saisissez le n° de série de la pièce déposée.")]
    if errors:
        raise ValidationError(errors)


def _declare_removed(removed_item, number, *, user, at, machine, component, work_order):
    """Pièce déposée sérialisée sans unité connue : l'unité est déclarée par son n°."""
    [number] = serials.normalize([number], field="removed_serial_number")
    if SerialUnit.objects.filter(item=removed_item, serial_number=number).exists():
        raise ValidationError({"removed_serial_number": [_("N° déjà connu pour cet article.")]})
    return serials.create_unit(
        removed_item,
        number,
        state=SerialState.MOUNTED,
        event_type=SerialEventType.DECLARED,
        user=user,
        at=at,
        condition=SerialCondition.USED,
        machine=machine,
        component=component,
        work_order=work_order,
        comment=_("N° saisi à la dépose."),
    )


def _return_warehouse(work_order, warehouse):
    if warehouse is not None:
        if warehouse.site.organisation_id != work_order.organisation_id:
            raise ValidationError({"return_warehouse": [_("Magasin inconnu.")]})
        return warehouse
    default = Warehouse.objects.filter(site_id=work_order.site_id, is_default=True).first()
    if default is None:
        raise ValidationError({"return_warehouse": [_("Choisissez le magasin de retour.")]})
    return default


def _dispatch_removed(
    unit, destination, *, user, at, machine, component, work_order, reason, return_warehouse
):
    """Dépose de l'unité puis sa destination : à réparer, retour en stock ou rebut."""
    serials.transition(
        unit,
        SerialState.REMOVED,
        SerialEventType.REMOVED,
        user=user,
        at=at,
        machine=machine,
        component=component,
        work_order=work_order,
        comment=str(reason),
    )
    if destination == RemovalDestination.STOCK:
        warehouse = _return_warehouse(work_order, return_warehouse)
        line = stock.line_for(unit.item, warehouse)
        cost = line.average_cost if line.average_cost > 0 else (unit.item.reference_cost or 0)
        stock.return_to_stock(
            unit.item,
            warehouse,
            1,
            cost,
            user=user,
            performed_at=at,
            serial_units=[unit],
            condition=SerialCondition.USED,
            comment=_("Déposée par %(code)s") % {"code": work_order.code},
        )
    elif destination == RemovalDestination.SCRAP:
        serials.transition(
            unit,
            SerialState.SCRAPPED,
            SerialEventType.SCRAPPED,
            user=user,
            at=at,
            work_order=work_order,
            comment=str(reason),
        )


@transaction.atomic
def replace_component(
    work_order: WorkOrder,
    *,
    user,
    component: Asset,
    removal_reason: LookupValue | None,
    item=None,
    warehouse=None,
    quantity: Decimal = Decimal(1),
    removal_comment: str = "",
    serial_unit: SerialUnit | None = None,
    removed_serial_number: str = "",
    removed_unit_destination: str = "",
    return_warehouse=None,
) -> MountingHistory:
    """Dépose la pièce montée sur `component` et pose `item` (par défaut sa pièce de
    remplacement), sortie du stock pour l'OT. Rend la nouvelle pose."""
    component = Asset.objects.select_for_update().get(pk=component.pk)
    item = item or component.spare_item
    quantity = Decimal(quantity) if quantity is not None else None
    _check(work_order, component, removal_reason, item, quantity)
    current = (
        MountingHistory.objects.select_for_update(of=("self",))
        .filter(asset=component, removed_at__isnull=True)
        .select_related("serial_unit", "item")
        .first()
    )
    old_unit = current.serial_unit if current is not None else None
    removed_item = current.item if current is not None and current.item_id else component.spare_item
    destination = (removed_unit_destination or "").strip().upper()
    _check_serials(
        item, serial_unit, quantity, removed_item, old_unit, removed_serial_number, destination
    )
    machine = root_machine(component)
    part = _consume(
        work_order,
        item,
        warehouse,
        quantity,
        user=user,
        serial_unit=serial_unit,
        mount_on=(machine, component),
    )
    now = timezone.now()
    if current is None:  # premier remplacement : la pièce d'origine entre dans l'historique
        current = MountingHistory(
            asset=component,
            machine=machine,
            item=component.spare_item,
            mounted_at=_start_of(component.installed_on, timezone.get_current_timezone()),
            created_by=user,
        )
    # Lot 15 (D17) : compteur de la machine et usage pendant le montage.
    counter = meters.machine_meter(machine, component.expected_life_unit) if machine else None
    reading = counter.current_value if counter is not None else None
    current.meter_at_removal = reading
    current.usage = component.usage_since_install - (current.usage_at_mount or 0)
    if (
        old_unit is None
        and removed_serial_number
        and destination
        and serials.is_serial(removed_item)
    ):
        old_unit = _declare_removed(
            removed_item,
            removed_serial_number,
            user=user,
            at=now,
            machine=machine,
            component=component,
            work_order=work_order,
        )
        current.serial_unit = old_unit
    if old_unit is not None or serials.is_serial(removed_item):
        current.removal_destination = destination
    current.removed_at = now
    current.removal_reason = removal_reason
    current.removal_comment = (removal_comment or "").strip()
    current.removal_work_order = work_order
    current.updated_by = user
    current.save()
    if old_unit is not None:
        _dispatch_removed(
            old_unit,
            destination,
            user=user,
            at=now,
            machine=machine,
            component=component,
            work_order=work_order,
            reason=removal_reason,
            return_warehouse=return_warehouse,
        )
    start = Decimal(0)
    if serial_unit is not None:
        serial_unit = SerialUnit.objects.get(pk=serial_unit.pk)
        start = serial_unit.usage_since_repair
        if not serial_unit.usage_unit and component.expected_life_unit in LIFE_UNITS:
            serial_unit.usage_unit = component.expected_life_unit
            serial_unit.save(update_fields=["usage_unit", "updated_at"])
    mounted = MountingHistory.objects.create(
        asset=component,
        machine=machine,
        item=item,
        quantity=quantity,
        mounted_at=now,
        mount_work_order=work_order,
        work_order_part=part,
        replaces=current,
        meter_at_mount=reading,
        serial_unit=serial_unit,
        usage_at_mount=start,
        created_by=user,
        updated_by=user,
    )
    component.installed_on = timezone.localdate(now)
    component.usage_since_install = start
    component.life_alert_sent_at = None
    component.updated_by = user
    component.save(
        update_fields=[
            "installed_on",
            "usage_since_install",
            "life_alert_sent_at",
            "updated_by",
            "updated_at",
        ]
    )
    usage.check_threshold(component, now)
    return mounted
