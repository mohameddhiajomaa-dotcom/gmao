"""BC de réparation d'une unité sérialisée (lot 20.2, E75) : un BC brouillon au réparateur, une
ligne (l'article, quantité 1, magasin de retour), suivi et reçu comme tout BC. La ligne ne compte
pas « en commande » ; sa réception fait revenir l'unité au CUMP (`work.services.repairs`)."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.core.models.numbering import ObjectType
from apps.core.services.numbering import next_code
from apps.purchasing.models import PurchaseOrder, PurchaseOrderLine
from apps.purchasing.services.orders import _primary_contact, refresh_totals


@transaction.atomic
def create_for(repair, *, supplier, unit_price, user) -> PurchaseOrderLine:
    organisation = repair.organisation
    if supplier is None or supplier.organisation_id != organisation.pk:
        raise ValidationError({"repairer": [_("Choisissez le réparateur.")]})
    unit = repair.serial_unit
    currency = supplier.currency or organisation.currency
    order = PurchaseOrder.objects.create(
        organisation=organisation,
        site=repair.site,
        code=next_code(organisation.pk, ObjectType.PO, site=repair.site),
        supplier=supplier,
        buyer=user,
        supplier_contact=_primary_contact(supplier),
        currency=currency,
        exchange_rate=Decimal(1) if currency == organisation.currency else None,
        incoterm=supplier.incoterm or "",
        shipping_fee=0,
        payment_terms=supplier.payment_terms or "",
        requested_delivery_on=repair.expected_return_on,
        created_by=user,
        updated_by=user,
    )
    line = PurchaseOrderLine.objects.create(
        purchase_order=order,
        item=unit.item,
        description=_("Réparation %(item)s — n° %(serial)s (%(code)s)")
        % {"item": unit.item.name, "serial": unit.serial_number, "code": repair.code},
        quantity_ordered=Decimal(1),
        unit_price=Decimal(unit_price or 0),
        warehouse=repair.warehouse,
        requested_on=repair.expected_return_on,
        created_by=user,
        updated_by=user,
    )
    refresh_totals(order)
    return line
