"""Non-conformités des réceptions (SPEC 11.6, lot 10.1) : réclamation au fournisseur, retour,
résolution (avoir, remplacement, acceptation par dérogation)."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models.notifications import EventType
from apps.core.models.numbering import ObjectType
from apps.core.services.notifications import notify
from apps.core.services.numbering import next_code
from apps.inventory.services import stock
from apps.purchasing.models import (
    FollowUpEvent,
    NonConformity,
    NonConformityStatus,
    NonConformityType,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    ReceiptLine,
    Resolution,
)
from apps.purchasing.services.tracking import log, refresh_line

S = NonConformityStatus
PO = PurchaseOrderStatus


def _label(line: PurchaseOrderLine) -> str:
    return f"{line.item.code} {line.item.name}" if line.item_id else line.description


def _create(receipt_line: ReceiptLine, *, nc_type, quantity, description, in_stock, user):
    order = receipt_line.receipt.purchase_order
    line = receipt_line.purchase_order_line
    nc = NonConformity.objects.create(
        organisation_id=order.organisation_id,
        site_id=order.site_id,
        code=next_code(order.organisation_id, ObjectType.NC, site=order.site),
        receipt_line=receipt_line,
        purchase_order=order,
        supplier_id=order.supplier_id,
        item_id=line.item_id,
        nc_type=nc_type,
        quantity=quantity,
        description=(description or "").strip(),
        in_stock=in_stock,
        created_by=user,
        updated_by=user,
    )
    notify(
        [order.buyer],
        EventType.NONCONFORMITY,
        title=_("%(code)s : non-conformité sur %(order)s") % {"code": nc.code, "order": order.code},
        body=_("%(label)s — %(qty)s : %(description)s")
        % {"label": _label(line), "qty": quantity.normalize(), "description": nc.description},
        link=f"/purchasing/non-conformities?nc={nc.pk}",
    )
    return nc


def open_at_receipt(receipt_line: ReceiptLine, *, nc_type, description, user) -> NonConformity:
    """Refus à la réception : la quantité refusée n'est jamais entrée en stock."""
    return _create(
        receipt_line,
        nc_type=nc_type,
        quantity=receipt_line.quantity_rejected,
        description=description,
        in_stock=False,
        user=user,
    )


@transaction.atomic
def declare(receipt_line: ReceiptLine, *, nc_type, quantity, description, user) -> NonConformity:
    """Défaut constaté après l'entrée en stock (au montage, à l'inventaire…)."""
    receipt_line = (
        ReceiptLine.objects.select_for_update(of=("self",))
        .select_related("receipt__purchase_order__site", "purchase_order_line__item")
        .get(pk=receipt_line.pk)
    )
    errors = {}
    if nc_type not in NonConformityType.values:
        errors["nc_type"] = [_("Indiquez le type de non-conformité.")]
    if not (description or "").strip():
        errors["description"] = [_("Décrivez le défaut constaté.")]
    declared = receipt_line.nonconformities.filter(in_stock=True).aggregate(total=Sum("quantity"))[
        "total"
    ] or Decimal(0)
    available = receipt_line.quantity_accepted - declared
    if quantity is None or quantity <= 0 or quantity > available:
        errors["quantity"] = [
            _("Entre 0 et %(max)s (quantité acceptée non encore déclarée).")
            % {"max": max(available, Decimal(0)).normalize()}
        ]
    if errors:
        raise ValidationError(errors)
    return _create(
        receipt_line,
        nc_type=nc_type,
        quantity=quantity,
        description=description,
        in_stock=True,
        user=user,
    )


def _locked(nc: NonConformity) -> NonConformity:
    return (
        NonConformity.objects.select_for_update(of=("self",))
        .select_related(
            "purchase_order__organisation",
            "purchase_order__supplier",
            "purchase_order__buyer",
            "purchase_order__site",
            "receipt_line__purchase_order_line__item",
            "receipt_line__purchase_order_line__warehouse",
            "receipt_line__stock_movement__lot",
        )
        .get(pk=nc.pk)
    )


@transaction.atomic
def claim(nc: NonConformity, *, user, notify_supplier: bool = True) -> NonConformity:
    """Réclamation au fournisseur par e-mail (après validation), copie à l'acheteur.
    `notify_supplier=False` : réclamée sans e-mail (jeu de démonstration)."""
    from apps.purchasing.services.orders import recipients
    from apps.purchasing.tasks import send_claim

    nc = _locked(nc)
    if nc.status != S.OPEN:
        raise BusinessRuleError(_("Cette non-conformité est déjà réclamée."), code="not_open")
    if notify_supplier and not recipients(nc.purchase_order):
        raise BusinessRuleError(
            _("Aucune adresse e-mail pour ce fournisseur (contact ou tiers)."), code="no_address"
        )
    nc.status = S.CLAIMED
    nc.claimed_at = timezone.now()
    nc.updated_by = user
    nc.save(update_fields=["status", "claimed_at", "updated_by", "updated_at"])
    log(
        nc.purchase_order,
        FollowUpEvent.NOTE,
        user=user,
        line=nc.receipt_line.purchase_order_line,
        comment=_("Réclamation %(code)s envoyée") % {"code": nc.code},
    )
    if notify_supplier:
        transaction.on_commit(lambda: send_claim.delay(str(nc.pk)))
    return nc


def refresh_status(order: PurchaseOrder) -> None:
    """Statut du BC d'après les quantités acceptées (après un retour ou une dérogation)."""
    if order.status not in (PO.SENT, PO.CONFIRMED, PO.PARTIALLY_RECEIVED, PO.RECEIVED):
        return
    lines = list(order.lines.all())
    if all(line.quantity_received >= line.quantity_ordered for line in lines):
        status = PO.RECEIVED
    elif any(line.quantity_received > 0 for line in lines):
        status = PO.PARTIALLY_RECEIVED
    else:
        status = PO.CONFIRMED if order.confirmed_at else PO.SENT
    if status != order.status:
        order.status = status
        order.save(update_fields=["status", "updated_at"])
    for line in lines:
        line.purchase_order = order
        refresh_line(line)


def _requantify(nc: NonConformity, delta: Decimal, user) -> None:
    from apps.purchasing.services.on_order import refresh_order

    line = PurchaseOrderLine.objects.select_for_update().get(
        pk=nc.receipt_line.purchase_order_line_id
    )
    line.quantity_received += delta
    line.updated_by = user
    line.save(update_fields=["quantity_received", "updated_by", "updated_at"])
    order = PurchaseOrder.objects.select_for_update(of=("self",)).get(pk=nc.purchase_order_id)
    refresh_status(order)
    refresh_order(order)


@transaction.atomic
def record_return(
    nc: NonConformity, *, user, return_ref: str = "", returned_on=None, serial_units=None
) -> NonConformity:
    """Retour au fournisseur ; une quantité déjà en stock en sort au CUMP et redevient à
    recevoir. Article sérialisé : les unités choisies, sinon celles de la réception encore en
    stock si leur nombre est celui de la non-conformité."""
    nc = _locked(nc)
    if nc.status not in (S.OPEN, S.CLAIMED):
        raise BusinessRuleError(_("Cette non-conformité n'est plus à retourner."), code="closed")
    receipt_line = nc.receipt_line
    line = receipt_line.purchase_order_line
    if nc.in_stock:
        if receipt_line.stock_movement_id and line.item_id and line.warehouse_id:
            movements = stock.return_to_supplier(
                line.item,
                line.warehouse,
                nc.quantity,
                user=user,
                lot=receipt_line.stock_movement.lot,
                comment=f"{nc.code} — {nc.purchase_order.code}",
                serial_units=serial_units or _received_units(receipt_line, nc.quantity),
            )
            nc.return_movement = movements[0]
        _requantify(nc, -nc.quantity, user)
    nc.status = S.RETURNED
    nc.returned_at = returned_on or timezone.now()
    nc.return_ref = (return_ref or "").strip()
    nc.updated_by = user
    nc.save()
    log(
        nc.purchase_order,
        FollowUpEvent.NOTE,
        user=user,
        line=line,
        comment=_("Retour %(code)s %(ref)s") % {"code": nc.code, "ref": nc.return_ref},
    )
    return nc


def _received_units(receipt_line, quantity) -> list | None:
    """Unités de la réception encore en stock dans son magasin, si elles sont exactement
    `quantity` (sinon l'utilisateur les choisit)."""
    from apps.inventory.models import SerialState
    from apps.inventory.services import serials

    item = receipt_line.purchase_order_line.item
    if not serials.is_serial(item):
        return None
    units = list(
        receipt_line.stock_movement.serial_units.filter(
            state=SerialState.IN_STOCK,
            warehouse_id=receipt_line.purchase_order_line.warehouse_id,
        )
    )
    return units if len(units) == quantity else None


@transaction.atomic
def close(
    nc: NonConformity, *, user, resolution: str, comment: str = "", serial_numbers=None
) -> NonConformity:
    nc = _locked(nc)
    if nc.status == S.CLOSED:
        raise BusinessRuleError(_("Cette non-conformité est déjà clôturée."), code="closed")
    if resolution not in Resolution.values:
        raise ValidationError({"resolution": [_("Choisissez la résolution.")]})
    if resolution == Resolution.ACCEPTED_WITH_DEROGATION:
        if nc.status == S.RETURNED:
            raise BusinessRuleError(
                _("La marchandise est déjà retournée : pas de dérogation."), code="returned"
            )
        if not nc.in_stock:
            _accept_refused(nc, user, serial_numbers)
    nc.status = S.CLOSED
    nc.resolution = resolution
    nc.resolution_comment = (comment or "").strip()
    nc.closed_at = timezone.now()
    nc.closed_by = user
    nc.updated_by = user
    nc.save()
    return nc


def _accept_refused(nc: NonConformity, user, serial_numbers=None) -> None:
    """Dérogation sur une quantité refusée à la réception : elle entre en stock au coût de la
    ligne de réception, dans la limite du reste à recevoir."""
    receipt_line = nc.receipt_line
    line = PurchaseOrderLine.objects.select_related("item", "warehouse").get(
        pk=receipt_line.purchase_order_line_id
    )
    if nc.quantity > line.remaining:
        raise ValidationError(
            {
                "resolution": [
                    _("Au plus %(max)s restent à recevoir.") % {"max": line.remaining.normalize()}
                ]
            }
        )
    from apps.work.services import repairs

    if repairs.repair_of_line(line) is not None:  # lot 20.2 : réparation acceptée par dérogation
        nc.derogation_movement = repairs.receive_external(
            line, user=user, at=timezone.now(), cost=receipt_line.unit_cost
        )
    elif line.item_id and line.warehouse_id:
        nc.derogation_movement = stock.receive(
            line.item,
            line.warehouse,
            nc.quantity,
            receipt_line.unit_cost,
            user=user,
            lot_number=receipt_line.lot_number,
            expires_on=receipt_line.expires_on,
            comment=f"{nc.code} — {_('dérogation')}",
            serial_numbers=serial_numbers,
            supplier=nc.purchase_order.supplier,
        )
    _requantify(nc, nc.quantity, user)
