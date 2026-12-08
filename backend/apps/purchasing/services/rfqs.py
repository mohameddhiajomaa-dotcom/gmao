"""Demandes de prix (SPEC 11.5, lot 21, E76) : création depuis des lignes de DA approuvées ou des
articles du catalogue, fournisseurs consultés, envoi, offres, choix et clôture.

Une ligne de DA n'est que dans une demande de prix ouverte (brouillon ou envoyée) ; tant qu'elle
y est, « Créer le BC » la refuse (`orders.from_request_lines`). Un BC ne naît que des lignes de DA
(E37) : retenir une offre pour une ligne directe ne met à jour que la condition d'achat."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import CompanyStatus
from apps.core.models.numbering import ObjectType
from apps.core.services.numbering import next_code
from apps.purchasing.models import (
    OPEN_RFQ_STATES,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    QuoteStatus,
    Rfq,
    RfqLine,
    RfqStatus,
    RfqSupplier,
    SupplierItem,
)

S = RfqStatus
RESPONSE_DAYS = 7


def _stamp(row, user) -> None:
    if user is None:
        return
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


def _lock(rfq: Rfq) -> Rfq:
    return Rfq.objects.select_for_update(of=("self",)).select_related("organisation").get(pk=rfq.pk)


def _ensure(rfq: Rfq, *states, message: str | None = None) -> None:
    if rfq.status not in states:
        raise BusinessRuleError(
            message or _("Cette action n'est plus possible sur %(code)s.") % {"code": rfq.code},
            code="rfq_state",
        )


def open_rfq_of(request_line: PurchaseRequestLine) -> Rfq | None:
    """Demande de prix ouverte (brouillon ou envoyée) qui consulte cette ligne de DA."""
    line = (
        RfqLine.objects.filter(request_lines=request_line, rfq__status__in=OPEN_RFQ_STATES)
        .select_related("rfq")
        .first()
    )
    return line.rfq if line is not None else None


def _check_request_lines(lines, site, *, rfq: Rfq | None = None) -> list[PurchaseRequestLine]:
    """Verrouille et contrôle les lignes de DA : approuvées, du site, sans BC, non consultées."""
    if not lines:
        return []
    locked = list(
        PurchaseRequestLine.objects.select_for_update(of=("self",))
        .filter(pk__in=[line.pk for line in lines])
        .select_related("purchase_request", "item", "unit")
        .order_by("purchase_request__code", "created_at")
    )
    errors: list[str] = []
    for line in locked:
        request = line.purchase_request
        if request.organisation_id != site.organisation_id or request.site_id != site.pk:
            errors.append(_("La ligne de %(code)s est d'un autre site.") % {"code": request.code})
        if request.status != PurchaseRequestStatus.APPROVED:
            errors.append(_("%(code)s n'est pas approuvée.") % {"code": request.code})
        if line.purchase_order_line_id is not None:
            errors.append(_("Une ligne de %(code)s est déjà commandée.") % {"code": request.code})
        other = open_rfq_of(line)
        if other is not None and (rfq is None or other.pk != rfq.pk):
            errors.append(
                _("Une ligne de %(code)s est déjà en demande de prix %(rfq)s.")
                % {"code": request.code, "rfq": other.code}
            )
    if errors:
        raise ValidationError({"request_lines": errors})
    return locked


def _check_items(items, organisation) -> None:
    errors: list[str] = []
    for index, data in enumerate(items, start=1):
        item = data.get("item")
        quantity = data.get("quantity")
        if item is None or item.organisation_id != organisation.pk or item.deleted_at is not None:
            errors.append(_("Ligne %(n)s : article inconnu ou retiré du catalogue.") % {"n": index})
        if quantity is None or Decimal(quantity) <= 0:
            errors.append(_("Ligne %(n)s : quantité positive attendue.") % {"n": index})
    if errors:
        raise ValidationError({"items": errors})


def _build_lines(rfq: Rfq, request_lines: list, items, user) -> None:
    """Lignes de DA du même article et de la même unité regroupées ; hors catalogue : seules."""
    position = rfq.lines.aggregate(top=Max("position"))["top"] or 0
    groups: dict[tuple, list] = {}
    for line in request_lines:
        key = (line.item_id, line.unit_id) if line.item_id else ("free", line.pk)
        groups.setdefault(key, []).append(line)
    for group in groups.values():
        first = group[0]
        position += 1
        dates = [
            line.purchase_request.needed_by for line in group if line.purchase_request.needed_by
        ]
        row = RfqLine(
            rfq=rfq,
            position=position,
            item=first.item,
            description=first.description or (first.item.name if first.item_id else ""),
            quantity=sum((line.quantity for line in group), Decimal(0)),
            unit=first.unit or (first.item.stock_unit if first.item_id else None),
            needed_by=min(dates, default=None),
        )
        _stamp(row, user)
        row.save()
        row.request_lines.set(group)
    for data in items:
        item = data["item"]
        position += 1
        row = RfqLine(
            rfq=rfq,
            position=position,
            item=item,
            description=item.name,
            quantity=Decimal(data["quantity"]),
            unit=item.stock_unit,
            needed_by=data.get("needed_by"),
        )
        _stamp(row, user)
        row.save()


@transaction.atomic
def create(
    *,
    site,
    user,
    request_lines=(),
    items=(),
    suppliers=(),
    response_due_on=None,
    notes: str = "",
) -> Rfq:
    """Demande de prix brouillon d'un site ; réponse attendue à J+7 par défaut."""
    organisation = site.organisation
    request_lines, items = list(request_lines), list(items)
    if not request_lines and not items:
        raise ValidationError({"lines": [_("Ajoutez au moins une ligne.")]})
    locked = _check_request_lines(request_lines, site)
    _check_items(items, organisation)
    rfq = Rfq(
        organisation=organisation,
        site=site,
        code=next_code(organisation.pk, ObjectType.RFQ, site=site),
        buyer=user,
        response_due_on=response_due_on or timezone.localdate() + timedelta(days=RESPONSE_DAYS),
        notes=notes or "",
    )
    _stamp(rfq, user)
    rfq.save()
    _build_lines(rfq, locked, items, user)
    for supplier in suppliers:
        add_supplier(rfq, supplier, user=user)
    return rfq


@transaction.atomic
def add_lines(rfq: Rfq, *, user, request_lines=(), items=()) -> Rfq:
    rfq = _lock(rfq)
    _ensure(rfq, S.DRAFT, message=_("Les lignes ne changent plus une fois la demande envoyée."))
    request_lines, items = list(request_lines), list(items)
    if not request_lines and not items:
        raise ValidationError({"lines": [_("Ajoutez au moins une ligne.")]})
    locked = _check_request_lines(request_lines, rfq.site, rfq=rfq)
    _check_items(items, rfq.organisation)
    _build_lines(rfq, locked, items, user)
    return rfq


@transaction.atomic
def remove_line(line: RfqLine, *, user) -> None:
    rfq = _lock(line.rfq)
    _ensure(rfq, S.DRAFT, message=_("Les lignes ne changent plus une fois la demande envoyée."))
    line.delete()


@transaction.atomic
def update(rfq: Rfq, *, user, **fields) -> Rfq:
    unknown = set(fields) - {"response_due_on", "notes"}
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    rfq = _lock(rfq)
    _ensure(rfq, S.DRAFT, S.SENT)
    for field, value in fields.items():
        setattr(rfq, field, value if field != "notes" else (value or ""))
    if rfq.status == S.SENT and rfq.response_due_on is None:
        raise ValidationError({"response_due_on": [_("Indiquez la date limite de réponse.")]})
    _stamp(rfq, user)
    rfq.save()
    return rfq


def _check_supplier(rfq: Rfq, supplier) -> None:
    if supplier.organisation_id != rfq.organisation_id:
        raise ValidationError({"supplier": [_("Fournisseur inconnu.")]})
    if supplier.status == CompanyStatus.BLOCKED:
        raise BusinessRuleError(
            _("%(name)s est bloqué : il ne peut pas être consulté.") % {"name": supplier.name},
            code="blocked_supplier",
        )


@transaction.atomic
def add_supplier(rfq: Rfq, supplier, *, user, contact=None) -> RfqSupplier:
    rfq = _lock(rfq)
    _ensure(rfq, S.DRAFT, S.SENT)
    _check_supplier(rfq, supplier)
    if rfq.suppliers.filter(supplier=supplier).exists():
        raise ValidationError({"supplier": [_("Ce fournisseur est déjà consulté.")]})
    if contact is not None and contact.company_id != supplier.pk:
        raise ValidationError({"contact": [_("Ce contact n'est pas chez ce fournisseur.")]})
    row = RfqSupplier(rfq=rfq, supplier=supplier, contact=contact)
    _stamp(row, user)
    row.save()
    return row


@transaction.atomic
def remove_supplier(row: RfqSupplier, *, user) -> None:
    rfq = _lock(row.rfq)
    _ensure(rfq, S.DRAFT, S.SENT)
    if row.sent_at is not None or hasattr(row, "quote"):
        raise BusinessRuleError(
            _("Ce fournisseur a déjà reçu la demande : déclarez plutôt son déclin."),
            code="already_sent",
        )
    row.delete()


@transaction.atomic
def cancel(rfq: Rfq, *, user, reason: str) -> Rfq:
    rfq = _lock(rfq)
    _ensure(rfq, S.DRAFT, S.SENT)
    if RfqLine.objects.filter(rfq=rfq, quote_lines__awarded=True).exists():
        raise BusinessRuleError(
            _("Une ligne est déjà retenue : clôturez la demande."), code="already_awarded"
        )
    if not (reason or "").strip():
        raise ValidationError({"reason": [_("Indiquez le motif de l'annulation.")]})
    rfq.status = S.CANCELLED
    rfq.cancel_reason = reason.strip()
    _stamp(rfq, user)
    rfq.save()
    rfq.quotes.update(status=QuoteStatus.REJECTED)
    return rfq


def suggest_suppliers(rfq: Rfq) -> list[dict]:
    """Fournisseurs des conditions d'achat actives des articles de la demande (non bloqués),
    avec le meilleur rang du classement 10.2 parmi ces articles."""
    from apps.purchasing.services import ranking

    items = [line.item for line in rfq.lines.select_related("item") if line.item_id]
    consulted = set(rfq.suppliers.values_list("supplier_id", flat=True))
    rows: dict = {}
    if items:
        context = ranking._context(rfq.organisation, None, None, None)
        for item in items:
            item.organisation = rfq.organisation
            for row in ranking.rank_item(item, context=context)["rows"]:
                entry = rows.setdefault(
                    row["supplier"],
                    {
                        "supplier": row["supplier"],
                        "supplier_name": row["supplier_name"],
                        "items": 0,
                        "best_rank": row["rank"],
                        "is_main": False,
                        "consulted": row["supplier"] in consulted,
                    },
                )
                entry["items"] += 1
                entry["best_rank"] = min(entry["best_rank"], row["rank"])
                entry["is_main"] = entry["is_main"] or row["is_main"]
    statuses = dict(
        SupplierItem.objects.filter(supplier_id__in=list(rows))
        .values_list("supplier_id", "supplier__status")
        .distinct()
    )
    result = []
    for entry in rows.values():
        entry["status"] = statuses.get(entry["supplier"], "")
        result.append(entry)
    result.sort(key=lambda row: (row["best_rank"], -row["items"], row["supplier_name"]))
    return result


# Envoi (choix 9) : un PDF par fournisseur, après validation de la transaction.


def recipients(row: RfqSupplier) -> list[str]:
    """Contact choisi, sinon contact principal avec une adresse, sinon un contact avec une adresse,
    sinon l'adresse du tiers."""
    if row.contact is not None and row.contact.email:
        return [row.contact.email]
    supplier = row.supplier
    contact = supplier.contacts.filter(is_primary=True).exclude(email="").first() or (
        supplier.contacts.exclude(email="").first()
    )
    if contact is not None:
        return [contact.email]
    return [supplier.email] if supplier.email else []


def _mail(row: RfqSupplier) -> None:
    from apps.purchasing.tasks import send_rfq

    transaction.on_commit(lambda: send_rfq.delay(str(row.pk)))


@transaction.atomic
def send(rfq: Rfq, *, user, notify: bool = True) -> Rfq:
    """Brouillon → envoyée : chaque fournisseur consulté reçoit son PDF par e-mail.
    `notify=False` : envoyée sans e-mail (jeu de démonstration)."""
    rfq = _lock(rfq)
    _ensure(rfq, S.DRAFT, message=_("Cette demande a déjà été envoyée."))
    rows = list(rfq.suppliers.select_related("supplier", "contact"))
    errors: dict[str, list[str]] = {}
    if not rfq.lines.exists():
        errors["lines"] = [_("Ajoutez au moins une ligne.")]
    if not rows:
        errors["suppliers"] = [_("Consultez au moins un fournisseur.")]
    if rfq.response_due_on is None:
        errors["response_due_on"] = [_("Indiquez la date limite de réponse.")]
    if errors:
        raise ValidationError(errors)
    blocked = [row.supplier.name for row in rows if row.supplier.status == CompanyStatus.BLOCKED]
    if blocked:
        raise BusinessRuleError(
            _("Fournisseur bloqué : %(names)s.") % {"names": ", ".join(blocked)},
            code="blocked_supplier",
        )
    silent = [row.supplier.name for row in rows if not recipients(row)]
    if silent:
        raise BusinessRuleError(
            _("Aucune adresse e-mail pour : %(names)s.") % {"names": ", ".join(silent)},
            code="no_address",
        )
    now = timezone.now()
    rfq.status = S.SENT
    rfq.sent_at = now
    _stamp(rfq, user)
    rfq.save()
    for row in rows:
        row.sent_at = row.last_sent_at = now
        _stamp(row, user)
        row.save(update_fields=["sent_at", "last_sent_at", "updated_by", "updated_at"])
        if notify:
            _mail(row)
    return rfq


@transaction.atomic
def send_to(row: RfqSupplier, *, user, notify: bool = True) -> RfqSupplier:
    """Premier envoi à un fournisseur ajouté après coup, sinon relance (compteur)."""
    from apps.purchasing.models import InvitationStatus

    rfq = _lock(row.rfq)
    _ensure(rfq, S.SENT, message=_("Envoyez d'abord la demande de prix."))
    row = RfqSupplier.objects.select_related("supplier", "contact").get(pk=row.pk)
    if row.status != InvitationStatus.INVITED:
        raise BusinessRuleError(
            _("Ce fournisseur a déjà répondu ou décliné."), code="already_answered"
        )
    if row.supplier.status == CompanyStatus.BLOCKED:
        raise BusinessRuleError(
            _("%(name)s est bloqué : il ne peut pas être relancé.") % {"name": row.supplier.name},
            code="blocked_supplier",
        )
    if not recipients(row):
        raise BusinessRuleError(
            _("Aucune adresse e-mail pour : %(names)s.") % {"names": row.supplier.name},
            code="no_address",
        )
    now = timezone.now()
    if row.sent_at is None:
        row.sent_at = now
    else:
        row.reminder_count += 1
    row.last_sent_at = now
    _stamp(row, user)
    row.save()
    if notify:
        _mail(row)
    return row


@transaction.atomic
def decline(row: RfqSupplier, *, user, reason: str) -> RfqSupplier:
    from apps.purchasing.models import InvitationStatus

    rfq = _lock(row.rfq)
    _ensure(rfq, S.SENT, message=_("Envoyez d'abord la demande de prix."))
    if not (reason or "").strip():
        raise ValidationError({"reason": [_("Indiquez le motif.")]})
    if hasattr(row, "quote"):
        if row.quote.lines.filter(awarded=True).exists():
            raise BusinessRuleError(
                _("Une ligne de cette offre est retenue."), code="already_awarded"
            )
        row.quote.delete()
    row.status = InvitationStatus.DECLINED
    row.decline_reason = reason.strip()
    _stamp(row, user)
    row.save()
    return row


# Offres (choix 5 à 8) : saisies par l'acheteur, une par fournisseur consulté.


def is_equivalent(requested, offered) -> bool:
    """`offered` peut remplacer `requested` (équivalence déclarée, lot 4.1)."""
    from django.db.models import Q

    from apps.inventory.models import ItemEquivalence

    return ItemEquivalence.objects.filter(
        Q(item=requested, equivalent_item=offered)
        | Q(item=offered, equivalent_item=requested, two_way=True)
    ).exists()


def _check_quote_lines(rfq: Rfq, lines: list[dict]) -> list[str]:
    errors: list[str] = []
    seen: set = set()
    if not lines:
        return [_("Saisissez au moins un prix.")]
    for index, data in enumerate(lines, start=1):
        rfq_line = data.get("rfq_line")
        if rfq_line is None or rfq_line.rfq_id != rfq.pk:
            errors.append(_("Ligne %(n)s : ligne inconnue sur cette demande.") % {"n": index})
            continue
        if rfq_line.pk in seen:
            errors.append(_("Ligne %(n)s : déjà cotée.") % {"n": index})
        seen.add(rfq_line.pk)
        price = data.get("unit_price")
        if price is None or Decimal(price) < 0:
            errors.append(_("Ligne %(n)s : prix positif ou nul attendu.") % {"n": index})
        quantity = data.get("quantity")
        if quantity is not None and Decimal(quantity) <= 0:
            errors.append(_("Ligne %(n)s : quantité positive attendue.") % {"n": index})
        days = data.get("lead_time_days")
        if days is not None and int(days) < 0:
            errors.append(_("Ligne %(n)s : délai positif attendu.") % {"n": index})
        offered = data.get("offered_item")
        if offered is not None and offered.pk != rfq_line.item_id:
            if (
                rfq_line.item_id is None
                or offered.organisation_id != rfq.organisation_id
                or not is_equivalent(rfq_line.item, offered)
            ):
                errors.append(
                    _("Ligne %(n)s : l'équivalence de %(offered)s n'est pas déclarée.")
                    % {"n": index, "offered": offered.code}
                )
    return errors


@transaction.atomic
def record_quote(
    row: RfqSupplier,
    *,
    user,
    lines: list[dict],
    reference: str = "",
    received_on=None,
    valid_until=None,
    currency: str | None = None,
    exchange_rate=None,
    incoterm: str = "",
    payment_terms: str = "",
    shipping_fee=0,
    lead_time_days=None,
    notes: str = "",
):
    """Crée ou remplace l'offre du fournisseur (tant qu'aucune de ses lignes n'est retenue).
    Devise : celle du fournisseur par défaut ; taux : 1 dans la devise de l'organisation, sinon
    celui saisi, sinon celui du dernier BC envoyé dans la devise (peut rester vide)."""
    from apps.purchasing.models import InvitationStatus, Quote, QuoteLine
    from apps.purchasing.services import ranking

    rfq = _lock(row.rfq)
    _ensure(rfq, S.SENT, message=_("Les offres se saisissent sur une demande envoyée."))
    row = RfqSupplier.objects.select_related("supplier").get(pk=row.pk)
    existing = Quote.objects.filter(rfq_supplier=row).first()
    if existing is not None and existing.lines.filter(awarded=True).exists():
        raise BusinessRuleError(
            _("Une ligne de cette offre est retenue : elle ne se modifie plus."),
            code="already_awarded",
        )
    organisation = rfq.organisation
    currency = (currency or row.supplier.currency or organisation.currency).upper()
    errors: dict[str, list[str]] = {}
    if exchange_rate is not None and Decimal(exchange_rate) <= 0:
        errors["exchange_rate"] = [_("Taux positif attendu.")]
    if shipping_fee is not None and Decimal(shipping_fee) < 0:
        errors["shipping_fee"] = [_("Les frais de port ne peuvent pas être négatifs.")]
    if valid_until and received_on and valid_until < received_on:
        errors["valid_until"] = [_("La validité finit avant la réception de l'offre.")]
    line_errors = _check_quote_lines(rfq, lines)
    if line_errors:
        errors["lines"] = line_errors
    if errors:
        raise ValidationError(errors)
    if currency == organisation.currency:
        rate = Decimal(1)
    else:
        rate = exchange_rate or ranking.exchange_rate(organisation, currency)
    quote = existing or Quote(rfq=rfq, rfq_supplier=row)
    quote.reference = reference or ""
    quote.received_on = received_on or timezone.localdate()
    quote.valid_until = valid_until
    quote.currency = currency
    quote.exchange_rate = rate
    quote.incoterm = (incoterm or "").upper()
    quote.payment_terms = payment_terms or ""
    quote.shipping_fee = Decimal(shipping_fee or 0)
    quote.lead_time_days = lead_time_days
    quote.notes = notes or ""
    _stamp(quote, user)
    quote.save()
    quote.lines.all().delete()
    for data in lines:
        rfq_line = data["rfq_line"]
        offered = data.get("offered_item")
        line = QuoteLine(
            quote=quote,
            rfq_line=rfq_line,
            offered_item=offered
            if offered is not None and offered.pk != rfq_line.item_id
            else None,
            quantity=data.get("quantity") or rfq_line.quantity,
            unit_price=Decimal(data["unit_price"]),
            lead_time_days=data.get("lead_time_days"),
            comment=data.get("comment") or "",
        )
        _stamp(line, user)
        line.save()
    row.status = InvitationStatus.RESPONDED
    row.decline_reason = ""
    _stamp(row, user)
    row.save(update_fields=["status", "decline_reason", "updated_by", "updated_at"])
    return quote


# Choix (choix 3 et 4) : par ligne ; BC brouillon pour les lignes de DA ; conditions d'achat.


def _upsert_condition(item, quote, quote_line, user) -> SupplierItem:
    """Condition d'achat (article, fournisseur) au prix de l'offre ; un nouveau fournisseur, ou une
    condition réactivée, prend le rang suivant (jamais principal d'office)."""
    from apps.purchasing.models import PriceSource
    from apps.purchasing.services.conditions import save_supplier_item

    supplier = quote.supplier
    row = SupplierItem.objects.filter(item=item, supplier=supplier).first()
    if row is None or not row.is_active:
        top = (
            SupplierItem.objects.filter(item=item, is_active=True)
            .exclude(pk=row.pk if row is not None else None)
            .aggregate(top=Max("preference_rank"))["top"]
        )
        row = row or SupplierItem(item=item, supplier=supplier)
        row.is_active = True
        row.preference_rank = (top or 0) + 1
    row.unit_price = quote_line.unit_price
    row.currency = quote.currency
    lead = (
        quote_line.lead_time_days if quote_line.lead_time_days is not None else quote.lead_time_days
    )
    if lead is not None:
        row.lead_time_days = lead
    if quote.valid_until is not None:
        row.price_valid_until = quote.valid_until
    return save_supplier_item(
        row,
        user=user,
        on=quote.received_on,
        source=PriceSource.QUOTE,
        source_id=quote.pk,
    )


def _finish(rfq: Rfq, user) -> None:
    from apps.purchasing.models import Quote, QuoteStatus

    rfq.status = S.CLOSED
    rfq.closed_at = timezone.now()
    _stamp(rfq, user)
    rfq.save()
    Quote.objects.filter(rfq=rfq).exclude(lines__awarded=True).update(status=QuoteStatus.REJECTED)


@transaction.atomic
def select(quote, *, user, rfq_line_ids=None) -> dict:
    """Retient l'offre pour ses lignes cotées non encore attribuées (ou `rfq_line_ids`) :
    condition d'achat et prix historisé pour chaque ligne ; BC brouillon pour les lignes de DA ;
    la demande se clôt quand toutes ses lignes sont attribuées."""
    from apps.purchasing.models import Quote, QuoteLine, QuoteStatus
    from apps.purchasing.services import orders

    rfq = _lock(quote.rfq)
    _ensure(rfq, S.SENT, message=_("Seule une demande envoyée se décide."))
    quote = Quote.objects.select_related("rfq_supplier__supplier", "rfq").get(pk=quote.pk)
    supplier = quote.supplier
    if supplier.status == CompanyStatus.BLOCKED:
        raise BusinessRuleError(
            _("%(name)s est bloqué : son offre ne peut pas être retenue.")
            % {"name": supplier.name},
            code="blocked_supplier",
        )
    if quote.currency != rfq.organisation.currency and not quote.exchange_rate:
        raise ValidationError({"exchange_rate": [_("Indiquez le taux de change de l'offre.")]})
    quote_lines = list(
        QuoteLine.objects.filter(quote=quote)
        .select_related("rfq_line__item", "offered_item")
        .prefetch_related("rfq_line__request_lines")
        .order_by("rfq_line__position")
    )
    awarded = set(
        QuoteLine.objects.filter(rfq_line__rfq=rfq, awarded=True).values_list(
            "rfq_line_id", flat=True
        )
    )
    if rfq_line_ids is None:
        wanted = [line for line in quote_lines if line.rfq_line_id not in awarded]
    else:
        by_line = {line.rfq_line_id: line for line in quote_lines}
        errors: list[str] = []
        wanted = []
        for pk in dict.fromkeys(rfq_line_ids):
            line = by_line.get(pk)
            if line is None:
                errors.append(_("Une ligne choisie n'est pas cotée par ce fournisseur."))
            elif pk in awarded:
                errors.append(_("La ligne %(n)s est déjà retenue.") % {"n": line.rfq_line.position})
            else:
                wanted.append(line)
        if errors:
            raise ValidationError({"rfq_line_ids": errors})
    if not wanted:
        raise ValidationError({"rfq_line_ids": [_("Aucune ligne à retenir.")]})
    supplier_items = []
    request_lines = []
    for line in wanted:
        line.awarded = True
        _stamp(line, user)
        line.save(update_fields=["awarded", "updated_by", "updated_at"])
        item = line.offered_item or line.rfq_line.item
        if item is not None:
            supplier_items.append(_upsert_condition(item, quote, line, user))
        request_lines.extend(line.rfq_line.request_lines.all())
    order = None
    if request_lines:
        order = orders.from_request_lines(request_lines, supplier=supplier, user=user, quote=quote)
    quote.status = QuoteStatus.SELECTED
    _stamp(quote, user)
    quote.save(update_fields=["status", "updated_by", "updated_at"])
    if not RfqLine.objects.filter(rfq=rfq).exclude(quote_lines__awarded=True).exists():
        _finish(rfq, user)
    return {"purchase_order": order, "supplier_items": supplier_items}


@transaction.atomic
def close(rfq: Rfq, *, user) -> Rfq:
    """Clôture à la main : les offres sans ligne retenue passent « non retenues » ; les lignes de
    DA non attribuées redeviennent commandables."""
    rfq = _lock(rfq)
    _ensure(rfq, S.SENT, message=_("Seule une demande envoyée se clôture."))
    _finish(rfq, user)
    return rfq
