"""Expéditions annoncées par le fournisseur (conception § 14.3, expéditions simples E38) :
quantités par ligne, transporteur, suivi, douane pour l'import, arrivée prévue."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models.notifications import EventType
from apps.core.services.notifications import notify
from apps.purchasing.models import (
    ACTIVE_SHIPMENT_STATES,
    OPEN_ORDER_STATES,
    CustomsStatus,
    FollowUpEvent,
    PurchaseOrder,
    PurchaseOrderLine,
    Shipment,
    ShipmentLine,
    ShipmentStatus,
)
from apps.purchasing.services.tracking import log, refresh_line

FIELDS = {
    "supplier_shipment_ref",
    "shipped_on",
    "transport_mode",
    "carrier_name",
    "tracking_number",
    "tracking_url",
    "forwarder_name",
    "customs_status",
    "customs_ref",
    "eta",
    "status",
}
SETTABLE_STATES = (ShipmentStatus.ANNOUNCED, ShipmentStatus.IN_TRANSIT, ShipmentStatus.AT_CUSTOMS)


def in_transit(line: PurchaseOrderLine, *, exclude: Shipment | None = None) -> Decimal:
    """Quantité de la ligne sur les expéditions actives."""
    rows = ShipmentLine.objects.filter(
        purchase_order_line=line, shipment__status__in=ACTIVE_SHIPMENT_STATES
    )
    if exclude is not None:
        rows = rows.exclude(shipment=exclude)
    return rows.aggregate(total=Sum("quantity"))["total"] or Decimal(0)


def _summary(shipment: Shipment) -> str:
    parts = [shipment.carrier_name, shipment.tracking_number]
    if shipment.eta:
        parts.append(_("arrivée prévue le %(date)s") % {"date": shipment.eta.strftime("%d/%m/%Y")})
    return " · ".join(part for part in parts if part)


def _refresh(shipment: Shipment, *, reset_reminders: bool = False) -> None:
    order = shipment.purchase_order
    for line in PurchaseOrderLine.objects.filter(shipment_lines__shipment=shipment).distinct():
        line.purchase_order = order
        if reset_reminders and line.reminder_count:
            line.reminder_count = 0
            line.save(update_fields=["reminder_count", "updated_at"])
        refresh_line(line)


def _validate_fields(fields: dict) -> None:
    unknown = set(fields) - FIELDS
    if unknown:
        raise ValidationError({field: [_("Champ non modifiable.")] for field in unknown})
    if "status" in fields and fields["status"] not in SETTABLE_STATES:
        raise ValidationError(
            {"status": [_("La livraison passe par la réception ; l'annulation par « Annuler ».")]}
        )


@transaction.atomic
def announce(
    order: PurchaseOrder, *, user, lines: list[tuple[PurchaseOrderLine, Decimal]], **fields
) -> Shipment:
    order = (
        PurchaseOrder.objects.select_for_update(of=("self",))
        .select_related("supplier", "buyer")
        .get(pk=order.pk)
    )
    if order.status not in OPEN_ORDER_STATES:
        raise BusinessRuleError(_("Ce BC n'est pas en cours chez le fournisseur."), code="not_open")
    _validate_fields(fields)
    if not lines:
        raise ValidationError({"lines": [_("Indiquez au moins une ligne expédiée.")]})
    errors = []
    for line, quantity in lines:
        if line.purchase_order_id != order.pk:
            errors.append(_("Une ligne n'appartient pas au BC."))
        elif quantity is None or quantity <= 0:
            errors.append(_("Quantité expédiée positive attendue."))
        elif quantity > line.remaining - in_transit(line):
            errors.append(
                _("%(label)s : au plus %(max)s à expédier.")
                % {
                    "label": line.item.code if line.item_id else line.description,
                    "max": max(line.remaining - in_transit(line), Decimal(0)),
                }
            )
    if errors:
        raise ValidationError({"lines": errors})
    fields.setdefault(
        "customs_status",
        CustomsStatus.PENDING if order.supplier.is_import else CustomsStatus.NOT_REQUIRED,
    )
    shipment = Shipment.objects.create(
        purchase_order=order, created_by=user, updated_by=user, **fields
    )
    ShipmentLine.objects.bulk_create(
        ShipmentLine(
            shipment=shipment,
            purchase_order_line=line,
            quantity=quantity,
            created_by=user,
            updated_by=user,
        )
        for line, quantity in lines
    )
    _refresh(shipment, reset_reminders=True)
    log(order, FollowUpEvent.SHIPPED, user=user, comment=_summary(shipment))
    return shipment


@transaction.atomic
def update(shipment: Shipment, *, user, **fields) -> Shipment:
    shipment = (
        Shipment.objects.select_for_update(of=("self",))
        .select_related("purchase_order__buyer", "purchase_order__supplier")
        .get(pk=shipment.pk)
    )
    if shipment.status not in ACTIVE_SHIPMENT_STATES:
        raise BusinessRuleError(_("Cette expédition est close."), code="closed")
    _validate_fields(fields)
    old_customs = shipment.customs_status
    for field, value in fields.items():
        setattr(shipment, field, value)
    shipment.updated_by = user
    shipment.save()
    _refresh(shipment)
    order = shipment.purchase_order
    if shipment.customs_status != old_customs:
        label = CustomsStatus(shipment.customs_status).label
        log(
            order,
            FollowUpEvent.CUSTOMS_UPDATE,
            user=user,
            comment=" · ".join(part for part in (str(label), shipment.customs_ref) if part),
        )
        if shipment.customs_status == CustomsStatus.HELD:
            notify(
                [order.buyer],
                EventType.PO_LATE,
                title=_("%(code)s : marchandise bloquée en douane") % {"code": order.code},
                body=_summary(shipment),
                link=f"/purchasing/orders/{order.pk}",
            )
    return shipment


@transaction.atomic
def cancel(shipment: Shipment, *, user) -> Shipment:
    shipment = Shipment.objects.select_for_update(of=("self",)).get(pk=shipment.pk)
    if shipment.status not in ACTIVE_SHIPMENT_STATES:
        raise BusinessRuleError(_("Cette expédition est close."), code="closed")
    shipment.status = ShipmentStatus.CANCELLED
    shipment.updated_by = user
    shipment.save(update_fields=["status", "updated_by", "updated_at"])
    _refresh(shipment)
    log(shipment.purchase_order, FollowUpEvent.NOTE, user=user, comment=_("Expédition annulée"))
    return shipment


def deliver(shipment: Shipment, *, user, arrived_on) -> None:
    """Expédition réceptionnée (appelé par la réception, tâche 4)."""
    shipment.status = ShipmentStatus.DELIVERED
    shipment.arrived_on = arrived_on
    shipment.updated_by = user
    shipment.save(update_fields=["status", "arrived_on", "updated_by", "updated_at"])
