"""Pièces d'OT et stock (règle 8, E36) : réservation des pièces stockées des OT approuvés,
sortie et retour depuis l'OT ; la quantité utilisée et le coût d'une pièce stockée sont ceux de
ses mouvements (sorties − retours), au CUMP."""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Sum
from django.utils.translation import gettext as _

from apps.inventory.models import (
    ItemStock,
    MovementType,
    Reservation,
    ReservationStatus,
    StockPolicy,
)
from apps.inventory.services import stock
from apps.inventory.services.warehouses import default_warehouse
from apps.work.models import BaseState, WorkOrderPart
from apps.work.services import costs
from apps.work.services.orders import ensure_editable

ZERO = Decimal(0)
THOUSANDTH = Decimal("0.001")
RESERVING_STATES = {
    BaseState.APPROVED,
    BaseState.PLANNED,
    BaseState.WAITING_PARTS,
    BaseState.IN_PROGRESS,
}


def is_stocked(part: WorkOrderPart) -> bool:
    return part.item_id is not None and part.item.stock_policy == StockPolicy.STOCKED


def source_warehouse(part: WorkOrderPart):
    """Magasin source : celui de la pièce, sinon le magasin principal du site de l'OT."""
    return part.warehouse or default_warehouse(part.work_order.site)


def issued_net(part: WorkOrderPart) -> tuple[Decimal, Decimal]:
    """(quantité sortie nette, coût net) des sorties et retours de la pièce."""
    totals = part.stock_movements.filter(
        movement_type__in=[MovementType.ISSUE, MovementType.RETURN]
    ).aggregate(quantity=Sum("quantity"), cost=Sum("total_cost"))
    return -(totals["quantity"] or ZERO), -(totals["cost"] or ZERO)


def _sync(part: WorkOrderPart, *, user) -> WorkOrderPart:
    """Quantité utilisée, coût unitaire moyen et coût de la pièce depuis ses mouvements."""
    quantity, cost = issued_net(part)
    part.quantity_used = quantity
    part.cost = cost.quantize(THOUSANDTH, rounding=ROUND_HALF_UP)
    part.unit_cost = (
        (cost / quantity).quantize(THOUSANDTH, rounding=ROUND_HALF_UP) if quantity > 0 else None
    )
    part.updated_by = user
    part.save(
        update_fields=[
            "quantity_used",
            "cost",
            "unit_cost",
            "warehouse",
            "updated_by",
            "updated_at",
        ]
    )
    costs.refresh(part.work_order)
    return part


def _active(part: WorkOrderPart) -> Reservation | None:
    return (
        Reservation.objects.select_for_update()
        .filter(work_order_part=part, status=ReservationStatus.ACTIVE)
        .first()
    )


def _release(reservation: Reservation, *, user, status=ReservationStatus.RELEASED) -> None:
    line = ItemStock.objects.select_for_update().get(pk=reservation.item_stock_id)
    line.qty_reserved = max(line.qty_reserved - reservation.quantity, ZERO)
    line.save(update_fields=["qty_reserved", "updated_at"])
    reservation.status = status
    reservation.updated_by = user
    reservation.save(update_fields=["status", "updated_by", "updated_at"])


def _on_demand(part_id) -> None:
    from apps.purchasing.services.auto_requests import on_demand_part

    on_demand_part(part_id)


def _after_part(part: WorkOrderPart) -> None:
    """Après la validation : achat à la demande du besoin non couvert (lot 11.3), une fois la
    réservation posée. Une erreur du contrôle n'annule jamais l'enregistrement de la pièce."""
    part_id = part.pk
    transaction.on_commit(lambda: _on_demand(part_id), robust=True)


@transaction.atomic
def reserve_part(part: WorkOrderPart, *, user) -> Reservation | None:
    """(Re)pose la réservation d'une pièce stockée : prévu − déjà sorti, au plus le disponible."""
    current = _active(part)
    if current is not None:
        _release(current, user=user)
    work_order = part.work_order
    _after_part(part)
    if not is_stocked(part) or work_order.base_state not in RESERVING_STATES:
        return None
    warehouse = source_warehouse(part)
    if warehouse is None:
        return None
    issued, _cost = issued_net(part)
    line = stock.line_for(part.item, warehouse, lock=True)
    quantity = min(part.quantity_planned - issued, max(line.qty_available, ZERO))
    if quantity <= 0:
        return None
    line.qty_reserved += quantity
    line.save(update_fields=["qty_reserved", "updated_at"])
    stock.after_change(line)  # une réservation baisse le disponible (règle 9)
    needed = work_order.planned_start or work_order.due_date
    return Reservation.objects.create(
        item_stock=line,
        work_order=work_order,
        work_order_part=part,
        quantity=quantity,
        needed_on=needed.date() if needed else None,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def reserve(work_order, *, user) -> None:
    for part in work_order.parts.select_related("item", "warehouse"):
        reserve_part(part, user=user)


@transaction.atomic
def release(work_order, *, user) -> None:
    for reservation in Reservation.objects.select_for_update().filter(
        work_order=work_order, status=ReservationStatus.ACTIVE
    ):
        _release(reservation, user=user)


def release_part(part: WorkOrderPart, *, user) -> None:
    current = _active(part)
    if current is not None:
        _release(current, user=user)


# Crochets du workflow : `hook(work_order, user, from_state)`.


def on_approved(work_order, user, from_state) -> None:
    reserve(work_order, user=user)


def on_finished(work_order, user, from_state) -> None:
    release(work_order, user=user)


@transaction.atomic
def issue_part(
    part: WorkOrderPart,
    *,
    user,
    quantity,
    warehouse=None,
    lot=None,
    cost_center=None,
    serial_units=None,
    mount_on=None,
) -> stock.IssueResult:
    """Sortie de la pièce pour l'OT (règle 8) ; elle consomme d'abord sa réservation. Article
    sérialisé : seulement pour une pose (`mount_on`, par « Remplacer un composant »)."""
    work_order = part.work_order
    ensure_editable(work_order)
    if not is_stocked(part):
        raise ValidationError(
            {"item": [_("Cet article n'est pas stocké : saisissez la quantité utilisée.")]}
        )
    warehouse = warehouse or source_warehouse(part)
    if warehouse is None:
        raise ValidationError({"warehouse": [_("Choisissez un magasin.")]})
    if warehouse.site_id != work_order.site_id:
        raise ValidationError({"warehouse": [_("Le magasin doit être sur le site de l'OT.")]})
    reservation = _active(part)
    if reservation is not None and reservation.item_stock.warehouse_id != warehouse.pk:
        reservation = None
    result = stock.issue(
        part.item,
        warehouse,
        quantity,
        user=user,
        work_order=work_order,
        work_order_part=part,
        asset=work_order.asset,
        cost_center=cost_center or work_order.cost_center,
        lot=lot,
        reserved_for_this=reservation.quantity if reservation is not None else ZERO,
        serial_units=serial_units,
        mount_on=mount_on,
    )
    if reservation is not None and result.served > 0:
        consumed = min(reservation.quantity, result.served)
        reservation.quantity -= consumed
        if reservation.quantity <= 0:
            reservation.status = ReservationStatus.CONSUMED
        reservation.updated_by = user
        reservation.save(update_fields=["quantity", "status", "updated_by", "updated_at"])
    part.warehouse = warehouse
    _sync(part, user=user)
    return result


@transaction.atomic
def return_part(part: WorkOrderPart, *, user, quantity, lot=None):
    """Retour au magasin d'une pièce sortie, au coût moyen de ses sorties (E36). Une unité
    sérialisée posée revient par sa dépose (« Remplacer un composant »)."""
    work_order = part.work_order
    ensure_editable(work_order)
    if part.item.tracking == "SERIAL":
        raise ValidationError({"quantity": [_("Déposez l'unité avec « Remplacer un composant ».")]})
    quantity = Decimal(quantity)
    issued, cost = issued_net(part)
    if quantity <= 0 or quantity > issued:
        raise ValidationError(
            {
                "quantity": [
                    _("Entre 0 et %(qty)s (quantité sortie).") % {"qty": f"{issued.normalize():f}"}
                ]
            }
        )
    unit_cost = cost / issued
    first_issue = (
        part.stock_movements.filter(movement_type=MovementType.ISSUE, cost_center__isnull=False)
        .select_related("cost_center")
        .first()
    )
    movement = stock.return_to_stock(
        part.item,
        part.warehouse or source_warehouse(part),
        quantity,
        unit_cost,
        user=user,
        work_order=work_order,
        work_order_part=part,
        asset=work_order.asset,
        cost_center=first_issue.cost_center if first_issue else None,
        lot=lot,
    )
    _sync(part, user=user)
    return movement
