"""Quantités en commande (lot 9, E37) : pour un article stocké et un magasin,
lignes de DA approuvées pas encore parties chez le fournisseur (sans BC, ou dans un BC encore en
brouillon) + reste à recevoir des lignes de BC envoyés. Ce module n'écrit que `qty_on_order`."""

from decimal import Decimal

from django.db.models import DecimalField, F, Q, Sum, Value
from django.db.models.functions import Greatest

from apps.inventory.models import ItemStock, StockPolicy
from apps.inventory.services import stock
from apps.purchasing.models import (
    OPEN_ORDER_STATES,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    PurchaseRequestLine,
    PurchaseRequestStatus,
)

ZERO = Decimal(0)
QTY = DecimalField(max_digits=14, decimal_places=3)


def quantity_on_order(item, warehouse) -> Decimal:
    requested = PurchaseRequestLine.objects.filter(
        item=item,
        warehouse=warehouse,
        purchase_request__deleted_at__isnull=True,
        purchase_request__status__in=[
            PurchaseRequestStatus.APPROVED,
            PurchaseRequestStatus.ORDERED,
        ],
    ).filter(
        Q(purchase_order_line__isnull=True)
        | Q(purchase_order_line__purchase_order__status=PurchaseOrderStatus.DRAFT)
    )
    ordered = PurchaseOrderLine.objects.filter(
        item=item,
        warehouse=warehouse,
        purchase_order__deleted_at__isnull=True,
        purchase_order__status__in=OPEN_ORDER_STATES,
        component_repair__isnull=True,  # lot 20.2 : une réparation n'est pas une commande
    )
    return (requested.aggregate(total=Sum("quantity"))["total"] or ZERO) + (
        ordered.aggregate(
            total=Sum(
                Greatest(
                    F("quantity_ordered") - F("quantity_received"), Value(ZERO), output_field=QTY
                )
            )
        )["total"]
        or ZERO
    )


def refresh(item, warehouse) -> None:
    if item is None or warehouse is None or item.stock_policy != StockPolicy.STOCKED:
        return
    quantity = quantity_on_order(item, warehouse)
    existing = ItemStock.objects.filter(item=item, warehouse=warehouse)
    if quantity == 0 and not existing.exists():
        return
    line = stock.line_for(item, warehouse, lock=True)
    if line.qty_on_order != quantity:
        line.qty_on_order = quantity
        line.save(update_fields=["qty_on_order", "updated_at"])


def refresh_pairs(pairs) -> None:
    for item, warehouse in {(item, warehouse) for item, warehouse in pairs}:
        refresh(item, warehouse)


def refresh_request(request) -> None:
    """Recalcule les quantités en commande touchées par une DA."""
    refresh_pairs(
        (line.item, line.warehouse)
        for line in request.lines.select_related("item", "warehouse")
        if line.item_id and line.warehouse_id
    )


def refresh_order(order) -> None:
    """Recalcule les quantités en commande touchées par un BC."""
    refresh_pairs(
        (line.item, line.warehouse)
        for line in order.lines.select_related("item", "warehouse")
        if line.item_id and line.warehouse_id
    )
