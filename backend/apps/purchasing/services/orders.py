"""Bons de commande (SPEC 11.6, E37) : créés depuis les lignes de DA approuvées, envoyés en PDF
par e-mail (après validation de la transaction), annulés ou clôturés."""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import CompanyStatus
from apps.core.models.numbering import ObjectType
from apps.core.services.numbering import next_code
from apps.purchasing.models import (
    PriceSource,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    SupplierItem,
)
from apps.purchasing.models.tracking import FollowUpChannel, FollowUpEvent
from apps.purchasing.services import tracking
from apps.purchasing.services.conditions import record_price

S = PurchaseOrderStatus
THOUSANDTH = Decimal("0.001")
ORDER_FIELDS = {
    "requested_delivery_on",
    "exchange_rate",
    "incoterm",
    "shipping_fee",
    "payment_terms",
    "notes",
    "supplier_contact",
}


def _money(value) -> Decimal:
    return Decimal(value).quantize(THOUSANDTH, rounding=ROUND_HALF_UP)


def tnd_rate(order: PurchaseOrder) -> Decimal | None:
    """Taux vers la devise de l'organisation : 1 en TND, sinon le taux saisi sur le BC."""
    if order.currency == order.organisation.currency:
        return Decimal(1)
    return order.exchange_rate or None


def unit_cost_tnd(order: PurchaseOrder, price) -> Decimal | None:
    """Prix du BC converti en TND (4 décimales) ; `None` en devise sans taux."""
    rate = tnd_rate(order)
    if rate is None or price is None:
        return None
    return (Decimal(price) * rate).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def to_tnd(order: PurchaseOrder, amount) -> Decimal | None:
    """Montant du BC converti en TND (3 décimales) ; `None` en devise sans taux."""
    rate = tnd_rate(order)
    if rate is None or amount is None:
        return None
    return (Decimal(amount) * rate).quantize(THOUSANDTH, rounding=ROUND_HALF_UP)


def _ensure_draft(order: PurchaseOrder) -> None:
    if order.status != S.DRAFT:
        raise BusinessRuleError(_("Seul un BC en brouillon se modifie."), code="not_draft")


def refresh_totals(order: PurchaseOrder) -> PurchaseOrder:
    lines = list(order.lines.all())
    total = sum((line.amount for line in lines), Decimal(0)) + (order.shipping_fee or 0)
    tax = sum((line.amount * line.vat_rate / 100 for line in lines), Decimal(0))
    order.total_excl_tax = _money(total)
    order.total_tax = _money(tax)
    order.save(update_fields=["total_excl_tax", "total_tax", "updated_at"])
    return order


def _primary_contact(supplier):
    return supplier.contacts.filter(is_primary=True).exclude(email="").first() or (
        supplier.contacts.exclude(email="").first()
    )


@transaction.atomic
def from_request_lines(
    lines: list[PurchaseRequestLine], *, supplier, user, quote=None
) -> PurchaseOrder:
    """Un BC brouillon pour `supplier` à partir de lignes de DA approuvées d'un même site.
    Une ligne en demande de prix ouverte n'est commandée que par l'offre retenue (`quote`) de
    cette demande (lot 21, E76)."""
    from apps.purchasing.services.rfqs import open_rfq_of

    lines = list(
        PurchaseRequestLine.objects.select_for_update(of=("self",))
        .filter(pk__in=[line.pk for line in lines])
        .select_related("purchase_request", "item", "work_order_part__work_order")
    )
    errors: list[str] = []
    if not lines:
        errors.append(_("Choisissez au moins une ligne de DA."))
    sites = {line.purchase_request.site_id for line in lines}
    if len(sites) > 1:
        errors.append(_("Les lignes doivent venir de DA d'un même site."))
    for line in lines:
        label = line.purchase_request.code
        if line.purchase_request.status != PurchaseRequestStatus.APPROVED:
            errors.append(_("%(code)s n'est pas approuvée.") % {"code": label})
        if line.purchase_order_line_id is not None:
            errors.append(_("Une ligne de %(code)s est déjà commandée.") % {"code": label})
        rfq = open_rfq_of(line)
        if rfq is not None and (quote is None or quote.rfq_id != rfq.pk):
            errors.append(
                _("%(code)s est en demande de prix %(rfq)s.") % {"code": label, "rfq": rfq.code}
            )
    if lines and supplier.organisation_id != lines[0].purchase_request.organisation_id:
        errors.append(_("Fournisseur inconnu."))
    if errors:
        raise ValidationError({"lines": errors})
    first = lines[0].purchase_request
    organisation = first.organisation
    terms = _quote_terms(quote, supplier, organisation)
    currency = terms["currency"]
    order = PurchaseOrder.objects.create(
        organisation=organisation,
        site=first.site,
        code=next_code(organisation.pk, ObjectType.PO, site=first.site),
        supplier=supplier,
        buyer=user,
        supplier_contact=_primary_contact(supplier),
        quote=quote,
        **terms,
        requested_delivery_on=min(
            (line.purchase_request.needed_by for line in lines if line.purchase_request.needed_by),
            default=None,
        ),
        created_by=user,
        updated_by=user,
    )
    awarded = _awarded_quote_lines(quote)
    for line in lines:
        quote_line = awarded.get(line.pk)
        item = line.item
        if quote_line is not None and quote_line.offered_item_id:
            item = quote_line.offered_item  # équivalent proposé et retenu (E76)
        condition = (
            SupplierItem.objects.filter(item=item, supplier=supplier).first()
            if item is not None
            else None
        )
        if quote_line is not None:
            price = quote_line.unit_price
        elif condition is not None and condition.currency == currency:
            price = condition.unit_price
        elif currency == organisation.currency:
            price = line.estimated_unit_price or (line.item.reference_cost if line.item_id else 0)
        else:
            price = condition.unit_price if condition is not None else Decimal(0)
        part = line.work_order_part
        description = line.description or (line.item.name if line.item_id else "")
        if item is not None and item != line.item:
            description = item.name
        order_line = PurchaseOrderLine.objects.create(
            purchase_order=order,
            item=item,
            supplier_item=condition,
            description=description,
            quantity_ordered=line.quantity,
            unit_price=price or Decimal(0),
            warehouse=line.warehouse,
            work_order=part.work_order if part is not None and line.warehouse_id is None else None,
            requested_on=line.purchase_request.needed_by,
            created_by=user,
            updated_by=user,
        )
        line.purchase_order_line = order_line
        line.save(update_fields=["purchase_order_line", "updated_at"])
    for request in {line.purchase_request for line in lines}:
        if not request.lines.filter(purchase_order_line__isnull=True).exists():
            PurchaseRequest.objects.filter(pk=request.pk).update(
                status=PurchaseRequestStatus.ORDERED
            )
    refresh_totals(order)
    _refresh_on_order(order)
    return order


def _quote_terms(quote, supplier, organisation) -> dict:
    """Devise, taux et conditions du BC : ceux de l'offre retenue, sinon du fournisseur. Les
    frais de port de l'offre ne vont que sur son premier BC."""
    if quote is None:
        currency = supplier.currency or organisation.currency
        return {
            "currency": currency,
            "exchange_rate": Decimal(1) if currency == organisation.currency else None,
            "incoterm": supplier.incoterm or "",
            "shipping_fee": supplier.shipping_fee or 0,
            "payment_terms": supplier.payment_terms or "",
        }
    currency = quote.currency
    rfq = quote.rfq
    reference = quote.reference or "—"
    received = quote.received_on.strftime("%d/%m/%Y") if quote.received_on else "—"
    return {
        "currency": currency,
        "exchange_rate": Decimal(1) if currency == organisation.currency else quote.exchange_rate,
        "incoterm": quote.incoterm or supplier.incoterm or "",
        "shipping_fee": 0 if quote.purchase_orders.exists() else quote.shipping_fee,
        "payment_terms": quote.payment_terms or supplier.payment_terms or "",
        "notes": _("Selon votre offre %(ref)s du %(date)s (demande de prix %(rfq)s).")
        % {"ref": reference, "date": received, "rfq": rfq.code},
    }


def _awarded_quote_lines(quote) -> dict:
    """Ligne de DA → ligne d'offre retenue qui la couvre."""
    if quote is None:
        return {}
    awarded = {}
    for quote_line in quote.lines.filter(awarded=True).select_related("offered_item"):
        for request_line in quote_line.rfq_line.request_lines.all():
            awarded[request_line.pk] = quote_line
    return awarded


@transaction.atomic
def update_order(order: PurchaseOrder, *, user, **fields) -> PurchaseOrder:
    _ensure_draft(order)
    unknown = set(fields) - ORDER_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    for field, value in fields.items():
        setattr(order, field, value)
    if order.exchange_rate is not None and order.exchange_rate <= 0:
        raise ValidationError({"exchange_rate": [_("Taux positif attendu.")]})
    if (
        order.currency == order.organisation.currency
        and order.exchange_rate is not None
        and order.exchange_rate != 1
    ):  # audit, défaut 96
        raise ValidationError({"exchange_rate": [_("Un BC en monnaie locale a un taux de 1.")]})
    order.updated_by = user
    order.save()
    return refresh_totals(order)


@transaction.atomic
def save_line(line: PurchaseOrderLine, *, user) -> PurchaseOrderLine:
    _ensure_draft(line.purchase_order)
    errors: dict[str, list[str]] = {}
    if line.quantity_ordered is None or line.quantity_ordered <= 0:
        errors["quantity_ordered"] = [_("Quantité positive attendue.")]
    if line.unit_price is None or line.unit_price < 0:
        errors["unit_price"] = [_("Le prix ne peut pas être négatif.")]
    if line.vat_rate is None or not 0 <= line.vat_rate <= 100:
        errors["vat_rate"] = [_("Taux de TVA entre 0 et 100.")]
    if errors:
        raise ValidationError(errors)
    line.updated_by = user
    line.save()
    refresh_totals(line.purchase_order)
    return line


@transaction.atomic
def delete_line(line: PurchaseOrderLine, *, user) -> None:
    """Retire une ligne d'un BC brouillon ; les lignes de DA liées redeviennent à commander."""
    order = line.purchase_order
    _ensure_draft(order)
    request_lines = PurchaseRequestLine.objects.filter(purchase_order_line=line)
    requests = {row.purchase_request_id for row in request_lines}
    request_lines.update(purchase_order_line=None)
    PurchaseRequest.objects.filter(pk__in=requests, status=PurchaseRequestStatus.ORDERED).update(
        status=PurchaseRequestStatus.APPROVED
    )
    pair = (line.item, line.warehouse)
    line.delete()
    order.updated_by = user
    refresh_totals(order)
    from apps.purchasing.services import on_order

    on_order.refresh_pairs([pair])


def recipients(order: PurchaseOrder) -> list[str]:
    contact = order.supplier_contact
    if contact is not None and contact.email:
        return [contact.email]
    return [order.supplier.email] if order.supplier.email else []


@transaction.atomic
def send(order: PurchaseOrder, *, user, notify_supplier: bool = True) -> PurchaseOrder:
    """Envoie le BC au fournisseur (PDF par e-mail, après validation) ; historise les prix.
    `notify_supplier=False` : passe le BC à l'état envoyé sans e-mail (jeu de démonstration)."""
    order = (
        PurchaseOrder.objects.select_for_update(of=("self",))
        .select_related("supplier", "organisation")
        .get(pk=order.pk)
    )
    if order.status != S.DRAFT:
        raise BusinessRuleError(_("Ce BC a déjà été envoyé."), code="already_sent")
    if order.supplier.status == CompanyStatus.BLOCKED:
        raise BusinessRuleError(
            _("Fournisseur bloqué : aucun BC ne peut lui être envoyé."), code="blocked_supplier"
        )
    if order.currency != order.organisation.currency and not order.exchange_rate:
        raise ValidationError({"exchange_rate": [_("Indiquez le taux de change du BC.")]})
    if not order.lines.exists():
        raise ValidationError({"lines": [_("Ajoutez au moins une ligne.")]})
    if not recipients(order):
        raise BusinessRuleError(
            _("Aucune adresse e-mail pour ce fournisseur (contact ou tiers)."), code="no_address"
        )
    today = timezone.localdate()
    order.status = S.SENT
    order.sent_at = timezone.now()
    order.ordered_on = today
    order.updated_by = user
    order.save()
    for line in order.lines.select_related("supplier_item"):
        condition = line.supplier_item
        if (
            condition is not None
            and condition.currency == order.currency
            and condition.unit_price != line.unit_price
        ):
            condition.unit_price = line.unit_price
            condition.updated_by = user
            condition.save(update_fields=["unit_price", "updated_by", "updated_at"])
            record_price(
                condition,
                line.unit_price,
                order.currency,
                source=PriceSource.PURCHASE_ORDER,
                source_id=order.pk,
                on=today,
                user=user,
            )
    tracking.refresh_order_lines(order)
    tracking.log(
        order,
        FollowUpEvent.SENT,
        user=user,
        channel=FollowUpChannel.EMAIL if notify_supplier else "",
        comment=", ".join(recipients(order)) if notify_supplier else "",
    )
    _refresh_on_order(order)
    if notify_supplier:
        from apps.purchasing.tasks import send_purchase_order

        transaction.on_commit(lambda: send_purchase_order.delay(str(order.pk)))
    return order


@transaction.atomic
def cancel(order: PurchaseOrder, *, user, reason: str) -> PurchaseOrder:
    if order.status not in (S.DRAFT, S.SENT, S.CONFIRMED):
        raise BusinessRuleError(_("Ce BC ne s'annule plus."), code="not_cancellable")
    if order.lines.filter(quantity_received__gt=0).exists():
        raise BusinessRuleError(_("Une partie est reçue : clôturez le BC."), code="received")
    if not (reason or "").strip():
        raise ValidationError({"reason": [_("Indiquez le motif de l'annulation.")]})
    order.status = S.CANCELLED
    order.cancel_reason = reason.strip()
    order.updated_by = user
    order.save()
    request_lines = PurchaseRequestLine.objects.filter(purchase_order_line__purchase_order=order)
    requests = {line.purchase_request_id for line in request_lines}
    request_lines.update(purchase_order_line=None)
    PurchaseRequest.objects.filter(pk__in=requests, status=PurchaseRequestStatus.ORDERED).update(
        status=PurchaseRequestStatus.APPROVED
    )
    tracking.refresh_order_lines(order)
    _refresh_on_order(order)
    return order


@transaction.atomic
def close(order: PurchaseOrder, *, user) -> PurchaseOrder:
    if order.status in (S.DRAFT, S.CANCELLED, S.CLOSED):
        raise BusinessRuleError(_("Seul un BC envoyé se clôture."), code="not_closable")
    order.status = S.CLOSED
    order.updated_by = user
    order.save()
    tracking.refresh_order_lines(order)
    _refresh_on_order(order)
    return order


def _refresh_on_order(order: PurchaseOrder) -> None:
    from apps.purchasing.services import on_order

    on_order.refresh_order(order)
