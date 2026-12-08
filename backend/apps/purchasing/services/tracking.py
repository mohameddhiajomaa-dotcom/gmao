"""Suivi des commandes par ligne (conception § 14.3, règle 22) : accusé de réception, dates
promises, reports motivés, journal de suivi ; statut de suivi recalculé à chaque événement."""

from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import CompanyContact
from apps.core.models.notifications import EventType
from apps.core.services.notifications import notify
from apps.purchasing.models import (
    ACTIVE_SHIPMENT_STATES,
    OPEN_ORDER_STATES,
    FollowUpEvent,
    LineTracking,
    OrderFollowUp,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    Shipment,
    ShipmentStatus,
)

S = PurchaseOrderStatus
T = LineTracking
MANUAL_EVENTS = (FollowUpEvent.NOTE, FollowUpEvent.REMINDER)


def log(
    order: PurchaseOrder,
    event_type: str,
    *,
    user=None,
    line: PurchaseOrderLine | None = None,
    automatic: bool = False,
    channel: str = "",
    contact=None,
    old_date: date | None = None,
    new_date: date | None = None,
    comment: str = "",
    at=None,
) -> OrderFollowUp:
    return OrderFollowUp.objects.create(
        purchase_order=order,
        line=line,
        event_type=event_type,
        channel=channel,
        is_automatic=automatic,
        contact=contact,
        old_date=old_date,
        new_date=new_date,
        comment=(comment or "").strip(),
        author=user,
        occurred_at=at or timezone.now(),
        created_by=user,
        updated_by=user,
    )


def _shipment_state(line: PurchaseOrderLine) -> tuple[str | None, date | None]:
    """Statut (en douane ou expédiée) et plus proche arrivée prévue des expéditions actives."""
    shipments = list(
        Shipment.objects.filter(
            lines__purchase_order_line=line, status__in=ACTIVE_SHIPMENT_STATES
        ).distinct()
    )
    if not shipments:
        return None, None
    at_customs = any(row.status == ShipmentStatus.AT_CUSTOMS for row in shipments)
    etas = [row.eta for row in shipments if row.eta]
    return (T.AT_CUSTOMS if at_customs else T.SHIPPED), (min(etas) if etas else None)


def refresh_line(line: PurchaseOrderLine, *, save: bool = True) -> PurchaseOrderLine:
    """Statut de suivi et arrivée prévue, déduits de l'état du BC, des quantités acceptées,
    des expéditions actives et de la date promise."""
    order = line.purchase_order
    shipment_status, eta = _shipment_state(line)
    if order.status == S.DRAFT:
        status = ""
    elif line.quantity_received >= line.quantity_ordered:
        status = T.RECEIVED
    elif order.status == S.CANCELLED:
        status = T.CANCELLED
    elif order.status == S.CLOSED:
        status = T.PARTIALLY_RECEIVED if line.quantity_received > 0 else T.CANCELLED
    elif shipment_status is not None:
        status = shipment_status
    elif line.quantity_received > 0:
        status = T.PARTIALLY_RECEIVED
    elif line.promised_on is not None:
        status = T.CONFIRMED
    else:
        status = T.AWAITING_CONFIRMATION
    line.tracking_status = status
    line.expected_on = eta or line.promised_on
    if save:
        line.save(update_fields=["tracking_status", "expected_on", "updated_at"])
    return line


def refresh_order_lines(order: PurchaseOrder) -> None:
    for line in order.lines.all():
        line.purchase_order = order
        refresh_line(line)


def _locked(order: PurchaseOrder) -> PurchaseOrder:
    return (
        PurchaseOrder.objects.select_for_update(of=("self",))
        .select_related("supplier", "buyer", "site")
        .get(pk=order.pk)
    )


def _ensure_open(order: PurchaseOrder) -> None:
    if order.status not in OPEN_ORDER_STATES:
        raise BusinessRuleError(_("Ce BC n'est pas en cours chez le fournisseur."), code="not_open")


def _sent_on(order: PurchaseOrder) -> date:
    return timezone.localdate(order.sent_at) if order.sent_at else order.ordered_on


@transaction.atomic
def confirm(
    order: PurchaseOrder,
    *,
    user,
    supplier_order_ref: str = "",
    lines: list[tuple[PurchaseOrderLine, date]],
) -> PurchaseOrder:
    """Accusé de réception : n° du fournisseur et première date promise de chaque ligne."""
    order = _locked(order)
    _ensure_open(order)
    sent_on = _sent_on(order)
    for line, promised_on in lines:
        if line.purchase_order_id != order.pk:
            raise ValidationError({"lines": [_("Cette ligne n'appartient pas au BC.")]})
        line = PurchaseOrderLine.objects.select_for_update().get(pk=line.pk)
        if line.promised_on is not None:
            raise BusinessRuleError(
                _("Une date est déjà promise : reportez-la avec un motif."),
                code="already_promised",
            )
        if promised_on is None or (sent_on and promised_on < sent_on):
            raise ValidationError(
                {"promised_on": [_("La date promise ne peut pas précéder l'envoi du BC.")]}
            )
        line.purchase_order = order
        line.initial_promised_on = line.promised_on = promised_on
        line.reminder_count = 0
        line.updated_by = user
        line.save(
            update_fields=[
                "initial_promised_on",
                "promised_on",
                "reminder_count",
                "updated_by",
                "updated_at",
            ]
        )
        refresh_line(line)
    ref = (supplier_order_ref or "").strip()
    if ref:
        order.supplier_order_ref = ref
    if order.confirmed_at is None:
        order.confirmed_at = timezone.now()
    open_lines = order.lines.exclude(tracking_status__in=(T.RECEIVED, T.CANCELLED))
    if order.status == S.SENT and not open_lines.filter(promised_on__isnull=True).exists():
        order.status = S.CONFIRMED
    order.updated_by = user
    order.save()
    log(
        order,
        FollowUpEvent.CONFIRMED,
        user=user,
        comment=_("Accusé de réception %(ref)s") % {"ref": ref} if ref else "",
    )
    return order


def work_orders_of(line: PurchaseOrderLine) -> list:
    """OT qui attendent la ligne : destination de la ligne, OT des pièces et des DA."""
    found = {}
    if line.work_order_id:
        found[line.work_order_id] = line.work_order
    for request_line in line.request_lines.all():
        part = request_line.work_order_part
        if part is not None:
            found[part.work_order_id] = part.work_order
        request = request_line.purchase_request
        if request.work_order_id:
            found[request.work_order_id] = request.work_order
    return list(found.values())


@transaction.atomic
def reschedule(
    line: PurchaseOrderLine, *, user, new_date: date | None, reason: str
) -> PurchaseOrderLine:
    """Report de la date promise (règle 22) : motif obligatoire, historisé, notifié."""
    order = _locked(line.purchase_order)
    _ensure_open(order)
    line = PurchaseOrderLine.objects.select_for_update().get(pk=line.pk)
    line.purchase_order = order
    if line.promised_on is None:
        raise BusinessRuleError(
            _("Aucune date promise : enregistrez d'abord l'accusé de réception."),
            code="not_promised",
        )
    if line.quantity_received >= line.quantity_ordered:
        raise BusinessRuleError(_("Cette ligne est déjà reçue."), code="received")
    errors = {}
    if not (reason or "").strip():
        errors["reason"] = [_("Indiquez le motif du report.")]
    if new_date is None or new_date == line.promised_on:
        errors["new_promised_on"] = [_("Indiquez une nouvelle date.")]
    elif new_date < _sent_on(order):
        errors["new_promised_on"] = [_("La date promise ne peut pas précéder l'envoi du BC.")]
    if errors:
        raise ValidationError(errors)
    old = line.promised_on
    line.promised_on = new_date
    line.reschedule_count += 1
    line.reminder_count = 0
    line.updated_by = user
    line.save(
        update_fields=[
            "promised_on",
            "reschedule_count",
            "reminder_count",
            "updated_by",
            "updated_at",
        ]
    )
    refresh_line(line)
    log(
        order,
        FollowUpEvent.DATE_CHANGED,
        user=user,
        line=line,
        old_date=old,
        new_date=new_date,
        comment=reason,
    )
    recipients = {order.buyer_id: order.buyer}
    for work_order in work_orders_of(line):
        lead = work_order.lead_employee
        if lead is not None and lead.user_id:
            recipients[lead.user_id] = lead.user
    label = line.item.code if line.item_id else line.description
    notify(
        recipients.values(),
        EventType.PO_LATE,
        title=_("%(code)s : livraison reportée au %(date)s")
        % {"code": order.code, "date": new_date.strftime("%d/%m/%Y")},
        body=_("%(label)s — promise le %(old)s. Motif : %(reason)s")
        % {"label": label, "old": old.strftime("%d/%m/%Y"), "reason": reason.strip()},
        link=f"/purchasing/orders/{order.pk}",
    )
    return line


def add_note(
    order: PurchaseOrder,
    *,
    user,
    event_type: str,
    channel: str = "",
    comment: str = "",
    line: PurchaseOrderLine | None = None,
    contact=None,
) -> OrderFollowUp:
    """Échange noté à la main : note ou relance (appel, e-mail, visite)."""
    errors = {}
    if event_type not in MANUAL_EVENTS:
        errors["event_type"] = [_("Seules une note ou une relance s'ajoutent à la main.")]
    if not (comment or "").strip():
        errors["comment"] = [_("Décrivez l'échange.")]
    if line is not None and line.purchase_order_id != order.pk:
        errors["line"] = [_("Cette ligne n'appartient pas au BC.")]
    if (
        contact is not None
        and not CompanyContact.objects.filter(pk=contact.pk, company_id=order.supplier_id).exists()
    ):
        errors["contact"] = [_("Ce contact n'est pas chez le fournisseur.")]
    if errors:
        raise ValidationError(errors)
    if order.status == S.DRAFT:
        raise BusinessRuleError(_("Ce BC n'est pas encore envoyé."), code="draft")
    return log(
        order, event_type, user=user, line=line, channel=channel, contact=contact, comment=comment
    )
