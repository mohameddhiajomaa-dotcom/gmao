"""Conditions d'achat (SPEC 11.2) : un seul fournisseur principal actif par article ; chaque
changement de prix est historisé."""

from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.purchasing.models import PriceHistory, PriceSource, SupplierItem


def _stamp(row, user) -> None:
    if user is None:
        return
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


def record_price(
    row: SupplierItem,
    price: Decimal,
    currency: str,
    *,
    source: str = PriceSource.MANUAL,
    source_id=None,
    on: date | None = None,
    user=None,
) -> PriceHistory:
    return PriceHistory.objects.create(
        supplier_item=row,
        unit_price=price,
        currency=currency,
        effective_on=on or timezone.localdate(),
        source=source,
        source_object_id=source_id,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def save_supplier_item(
    row: SupplierItem,
    *,
    user,
    on: date | None = None,
    source: str = PriceSource.MANUAL,
    source_id=None,
) -> SupplierItem:
    errors: dict[str, list[str]] = {}
    if row.unit_price is None or row.unit_price < 0:
        errors["unit_price"] = [_("Le prix ne peut pas être négatif.")]
    if row.supplier.organisation_id != row.item.organisation_id:
        errors["supplier"] = [_("Fournisseur inconnu.")]
    elif (
        SupplierItem.objects.filter(item=row.item, supplier=row.supplier)
        .exclude(pk=row.pk)
        .exists()
    ):
        errors["supplier"] = [_("Ce fournisseur a déjà une condition pour cet article.")]
    if (row.preference_rank or 0) < 1:
        errors["preference_rank"] = [_("Rang à partir de 1.")]
    for field in ("pack_quantity", "min_order_qty"):
        if getattr(row, field) is not None and getattr(row, field) < 0:
            errors[field] = [_("La quantité ne peut pas être négative.")]
    if errors:
        raise ValidationError(errors)
    row.currency = (row.currency or row.supplier.currency or "TND").upper()
    if row.lead_time_days is None:
        row.lead_time_days = row.supplier.total_lead_time_days
    if row.purchase_unit_id is None:
        row.purchase_unit = row.item.purchase_unit or row.item.stock_unit
    previous = (
        SupplierItem.objects.filter(pk=row.pk).values_list("unit_price", "currency").first()
        if not row._state.adding
        else None
    )
    _stamp(row, user)
    row.save()
    if row.is_active and row.preference_rank == 1:
        SupplierItem.objects.filter(item=row.item, is_active=True, preference_rank=1).exclude(
            pk=row.pk
        ).update(preference_rank=2)
    if previous is None or (Decimal(previous[0]), previous[1]) != (row.unit_price, row.currency):
        record_price(
            row, row.unit_price, row.currency, source=source, source_id=source_id, on=on, user=user
        )
    return row


def main_supplier(item) -> SupplierItem | None:
    """Fournisseur principal (rang 1 actif), à défaut le mieux classé des actifs."""
    return (
        SupplierItem.objects.filter(item=item, is_active=True)
        .select_related("supplier")
        .order_by("preference_rank", "supplier__name")
        .first()
    )
