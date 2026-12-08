"""Réception des commandes (SPEC 11.6, lot 10.1) : totale ou partielle, contrôle de conformité ;
seule la quantité acceptée entre en stock, au prix du BC converti en TND (CUMP). Tout ou rien."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models.notifications import EventType
from apps.core.models.numbering import ObjectType
from apps.core.services.notifications import notify
from apps.core.services.numbering import next_code
from apps.inventory.services import stock
from apps.purchasing.models import (
    ACTIVE_SHIPMENT_STATES,
    OPEN_ORDER_STATES,
    FollowUpEvent,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    Receipt,
    ReceiptLine,
)
from apps.purchasing.services.tracking import log, refresh_line

S = PurchaseOrderStatus
NC_TYPES = ("QUANTITY", "QUALITY", "WRONG_ITEM", "DAMAGED", "DOCUMENTATION")
THOUSANDTH = Decimal("0.001")


def _decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except ArithmeticError:
        return None


def _check(index: int, data: dict, order: PurchaseOrder, errors: dict) -> None:
    key = f"lines.{index}"
    line = data.get("line")
    if line is None or line.purchase_order_id != order.pk:
        errors[f"{key}.line"] = [_("Cette ligne n'appartient pas au BC.")]
        return
    received = _decimal(data.get("quantity_received"))
    accepted = _decimal(data.get("quantity_accepted"))
    if received is None or received <= 0:
        errors[f"{key}.quantity_received"] = [_("Quantité reçue positive attendue.")]
        return
    if accepted is None or accepted < 0 or accepted > received:
        errors[f"{key}.quantity_accepted"] = [_("Entre 0 et la quantité reçue.")]
        return
    if accepted > line.remaining:
        errors[f"{key}.quantity_accepted"] = [
            _("Au plus %(max)s restent à recevoir.") % {"max": line.remaining.normalize()}
        ]
    if accepted < received:
        if data.get("nc_type") not in NC_TYPES:
            errors[f"{key}.nc_type"] = [_("Indiquez le type de non-conformité.")]
        if not (data.get("nc_description") or "").strip():
            errors[f"{key}.nc_description"] = [_("Décrivez le défaut constaté.")]


def _cost_work_order_parts(line: PurchaseOrderLine, unit_cost: Decimal, user) -> None:
    """Ligne destinée à un OT : la pièce liée prend le prix reçu en TND, son responsable est
    prévenu."""
    from apps.work.models import FINAL_STATES
    from apps.work.services import costs

    for request_line in line.request_lines.select_related(
        "work_order_part__work_order__lead_employee__user", "work_order_part__item"
    ):
        part = request_line.work_order_part
        if part is None:
            continue
        work_order = part.work_order
        if work_order.base_state not in FINAL_STATES:
            part.unit_cost = unit_cost.quantize(THOUSANDTH)
            part.cost = (part.quantity_used * part.unit_cost).quantize(THOUSANDTH)
            part.updated_by = user
            part.save(update_fields=["unit_cost", "cost", "updated_by", "updated_at"])
            costs.refresh(work_order)
        lead = work_order.lead_employee
        recipient = lead.user if lead is not None and lead.user_id else work_order.created_by
        if recipient is not None:
            notify(
                [recipient],
                EventType.PART_RECEIVED,
                title=_("%(code)s : pièce reçue") % {"code": work_order.code},
                body=_("%(part)s — %(order)s")
                % {
                    "part": part.item.name if part.item_id else part.description,
                    "order": line.purchase_order.code,
                },
                link=f"/work-orders/{work_order.pk}",
            )


@transaction.atomic
def receive(
    order: PurchaseOrder,
    *,
    user,
    lines: list[dict],
    delivery_note_ref: str = "",
    shipment=None,
    received_at=None,
    comment: str = "",
) -> Receipt:
    from apps.purchasing.services.on_order import refresh_order
    from apps.purchasing.services.orders import unit_cost_tnd
    from apps.purchasing.services.shipments import deliver
    from apps.work.services import repairs

    order = (
        PurchaseOrder.objects.select_for_update(of=("self",))
        .select_related("organisation", "site", "supplier", "buyer")
        .get(pk=order.pk)
    )
    if order.status not in OPEN_ORDER_STATES:
        raise BusinessRuleError(_("Ce BC n'est pas en cours chez le fournisseur."), code="not_open")
    if not lines:
        raise ValidationError({"lines": [_("Indiquez au moins une ligne reçue.")]})
    if shipment is not None and (
        shipment.purchase_order_id != order.pk or shipment.status not in ACTIVE_SHIPMENT_STATES
    ):
        raise ValidationError({"shipment": [_("Expédition inconnue ou close.")]})
    moment = received_at or timezone.now()
    if moment > timezone.now():
        raise ValidationError({"received_at": [_("Une réception ne se date pas dans le futur.")]})
    if order.sent_at is not None and moment < order.sent_at:  # audit, défaut 70
        raise ValidationError(
            {"received_at": [_("Une réception ne précède pas l'envoi du bon de commande.")]}
        )
    locked = {
        line.pk: line
        for line in PurchaseOrderLine.objects.select_for_update(of=("self",))
        .filter(purchase_order=order)
        .select_related("item", "warehouse")
    }
    rows = []
    for data in lines:
        line = data.get("line")
        rows.append({**data, "line": locked.get(line.pk) if line is not None else None})
    errors: dict = {}
    seen = set()
    for index, data in enumerate(rows):
        _check(index, data, order, errors)
        line = data["line"]
        if line is not None:
            if line.pk in seen:
                errors[f"lines.{index}.line"] = [_("Ligne en double.")]
            seen.add(line.pk)
    if errors:
        raise ValidationError(errors)

    receipt = Receipt.objects.create(
        purchase_order=order,
        shipment=shipment,
        code=next_code(order.organisation_id, ObjectType.RCPT, site=order.site),
        received_at=moment,
        received_by=user,
        delivery_note_ref=(delivery_note_ref or "").strip(),
        comment=(comment or "").strip(),
        created_by=user,
        updated_by=user,
    )
    opened = []
    for index, data in enumerate(rows):
        line = data["line"]
        line.purchase_order = order
        received = _decimal(data["quantity_received"])
        accepted = _decimal(data["quantity_accepted"])
        cost = unit_cost_tnd(order, line.unit_price) or Decimal(0)
        movement = None
        repair = repairs.repair_of_line(line)
        if accepted > 0 and repair is not None:
            # Lot 20.2 : BC de réparation — l'unité revient réparée, au CUMP (Q14).
            if accepted != 1:
                raise ValidationError(
                    {f"lines.{index}.quantity_accepted": [_("Une réparation se reçoit à l'unité.")]}
                )
            movement = repairs.receive_external(line, user=user, at=moment, cost=cost)
        elif accepted > 0 and line.item_id and line.warehouse_id:
            try:
                movement = stock.receive(
                    line.item,
                    line.warehouse,
                    accepted,
                    cost,
                    user=user,
                    lot_number=data.get("lot_number") or "",
                    expires_on=data.get("expires_on"),
                    performed_at=moment,
                    comment=f"{receipt.code} — {order.code}",
                    serial_numbers=data.get("serial_numbers") or None,
                    supplier=order.supplier,
                )
            except ValidationError as error:
                raise ValidationError(
                    {
                        f"lines.{index}.{field}": messages
                        for field, messages in error.message_dict.items()
                    }
                ) from error
        receipt_line = ReceiptLine.objects.create(
            receipt=receipt,
            purchase_order_line=line,
            quantity_received=received,
            quantity_accepted=accepted,
            quantity_rejected=received - accepted,
            unit_cost=cost,
            lot_number=(data.get("lot_number") or "").strip().upper(),
            expires_on=data.get("expires_on"),
            serial_numbers=list(movement.serial_units.values_list("serial_number", flat=True))
            if movement is not None
            else [],
            stock_movement=movement,
            created_by=user,
            updated_by=user,
        )
        if accepted > 0 and movement is None:
            _cost_work_order_parts(line, cost, user)
        line.quantity_received += accepted
        line.reminder_count = 0
        line.updated_by = user
        line.save(update_fields=["quantity_received", "reminder_count", "updated_by", "updated_at"])
        if received > accepted:
            opened.append((receipt_line, data))
    if shipment is not None:
        deliver(shipment, user=user, arrived_on=timezone.localdate(moment))
    order.status = (
        S.RECEIVED
        if all(line.quantity_received >= line.quantity_ordered for line in locked.values())
        else S.PARTIALLY_RECEIVED
    )
    order.updated_by = user
    order.save(update_fields=["status", "updated_by", "updated_at"])
    for line in locked.values():
        line.purchase_order = order
        refresh_line(line)
    log(
        order,
        FollowUpEvent.DELIVERED,
        user=user,
        comment=" · ".join(part for part in (receipt.code, receipt.delivery_note_ref) if part),
        at=moment,
    )
    _open_nonconformities(opened, user=user)
    refresh_order(order)
    return receipt


def _open_nonconformities(opened: list, *, user) -> None:
    """Refus à la réception : une non-conformité ouverte par ligne refusée."""
    from apps.purchasing.services.nonconformities import open_at_receipt

    for receipt_line, data in opened:
        open_at_receipt(
            receipt_line,
            nc_type=data["nc_type"],
            description=data["nc_description"],
            user=user,
        )
