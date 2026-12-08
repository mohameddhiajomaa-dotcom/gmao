"""Demandes d'achat (SPEC 11.4) : brouillon, soumission, approbation par niveaux, rejet,
annulation. Montants en TND."""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.models.numbering import ObjectType
from apps.core.services.notifications import notify
from apps.core.services.numbering import next_code
from apps.inventory.models import ItemStock, Reservation, ReservationStatus, StockPolicy
from apps.inventory.services.warehouses import default_warehouse
from apps.purchasing.models import (
    ApprovalDecision,
    PurchaseApproval,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    RequestOrigin,
)
from apps.purchasing.services import approvals
from apps.purchasing.services.conditions import main_supplier

S = PurchaseRequestStatus
OPEN_STATES = (S.DRAFT, S.SUBMITTED, S.APPROVED, S.ORDERED)
EDITABLE_FIELDS = {"priority", "needed_by", "preferred_supplier", "justification", "work_order"}
THOUSANDTH = Decimal("0.001")


def _money(value) -> Decimal:
    return Decimal(value).quantize(THOUSANDTH, rounding=ROUND_HALF_UP)


def estimated_price(item, organisation) -> Decimal | None:
    """Prix estimé en TND : condition d'achat principale si elle est dans la devise de
    l'organisation, sinon coût de référence de l'article (E37)."""
    condition = main_supplier(item)
    if condition is not None and condition.currency == organisation.currency:
        return _money(condition.unit_price)
    return item.reference_cost


def _build_lines(request: PurchaseRequest, lines: list[dict]) -> list[PurchaseRequestLine]:
    errors: list[str] = []
    rows = []
    for index, data in enumerate(lines, start=1):
        item = data.get("item")
        description = (data.get("description") or "").strip()
        quantity = data.get("quantity")
        if item is None and not description:
            errors.append(_("Ligne %(n)s : article ou désignation.") % {"n": index})
        if item is not None and item.organisation_id != request.organisation_id:
            errors.append(_("Ligne %(n)s : article inconnu.") % {"n": index})
        if quantity is None or Decimal(quantity) <= 0:
            errors.append(_("Ligne %(n)s : quantité positive attendue.") % {"n": index})
        warehouse = data.get("warehouse")
        if warehouse is not None and warehouse.site_id != request.site_id:
            errors.append(_("Ligne %(n)s : magasin d'un autre site.") % {"n": index})
        price = data.get("estimated_unit_price")
        if price is None and item is not None:
            price = estimated_price(item, request.organisation)
        if (
            warehouse is None
            and item is not None
            and item.stock_policy == StockPolicy.STOCKED
            and data.get("work_order_part") is None
        ):
            warehouse = default_warehouse(request.site)
        rows.append(
            PurchaseRequestLine(
                purchase_request=request,
                item=item,
                description=description,
                quantity=quantity,
                unit=data.get("unit") or (item.stock_unit if item is not None else None),
                estimated_unit_price=price,
                warehouse=warehouse,
                work_order_part=data.get("work_order_part"),
            )
        )
    if errors:
        raise ValidationError({"lines": errors})
    return rows


def _total(request: PurchaseRequest) -> None:
    request.estimated_total = _money(sum((line.amount for line in request.lines.all()), Decimal(0)))


def _stamp(row, user) -> None:
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


@transaction.atomic
def create_request(
    *, user, site, lines: list[dict], origin: str = RequestOrigin.MANUAL, **fields
) -> PurchaseRequest:
    unknown = set(fields) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    request = PurchaseRequest(
        organisation_id=site.organisation_id,
        site=site,
        origin=origin,
        requested_by=user,
        **fields,
    )
    if not lines:
        raise ValidationError({"lines": [_("Ajoutez au moins une ligne.")]})
    rows = _build_lines(request, lines)
    request.code = next_code(site.organisation_id, ObjectType.PR, site=site)
    _stamp(request, user)
    request.save()
    PurchaseRequestLine.objects.bulk_create(rows)
    _total(request)
    request.save(update_fields=["estimated_total"])
    return request


def _ensure(request: PurchaseRequest, *states, message: str, code: str) -> None:
    if request.status not in states:
        raise BusinessRuleError(message, code=code)


@transaction.atomic
def update_request(request: PurchaseRequest, *, user, lines=None, **fields) -> PurchaseRequest:
    _ensure(
        request,
        S.DRAFT,
        message=_("Une DA soumise ne se modifie plus : repassez-la en brouillon."),
        code="not_draft",
    )
    unknown = set(fields) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    for field, value in fields.items():
        setattr(request, field, value)
    if lines is not None:
        if not lines:
            raise ValidationError({"lines": [_("Ajoutez au moins une ligne.")]})
        rows = _build_lines(request, lines)
        request.lines.all().delete()
        PurchaseRequestLine.objects.bulk_create(rows)
    _total(request)
    request.updated_by = user
    request.save()
    return request


def _notify_level(request: PurchaseRequest) -> None:
    rule = approvals.current_rule(request)
    if rule is None:
        return
    recipients = approvals.holders(rule, request.site_id).exclude(pk=request.requested_by_id)
    notify(
        recipients,
        "APPROVAL_REQUIRED",
        title=_("DA %(code)s à approuver (%(amount)s TND)")
        % {"code": request.code, "amount": f"{request.estimated_total:.3f}"},
        body=_("Niveau %(level)s") % {"level": rule.level},
        link=f"/purchasing/requests/{request.pk}",
    )


def _refresh_on_order(request: PurchaseRequest) -> None:
    from apps.purchasing.services import on_order

    on_order.refresh_request(request)


@transaction.atomic
def submit(request: PurchaseRequest, *, user) -> PurchaseRequest:
    _ensure(request, S.DRAFT, message=_("Seule une DA en brouillon se soumet."), code="not_draft")
    lines = list(request.lines.all())
    if not lines:
        raise ValidationError({"lines": [_("Ajoutez au moins une ligne.")]})
    # Bloc 5.2 (E65) : le demandeur ne saisit plus de prix ; une ligne non chiffrée (texte libre
    # sans prix connu) ne bloque pas la soumission, la DA passe alors par tous les niveaux.
    _total(request)
    request.status = S.SUBMITTED
    levels = approvals.required_levels(request)
    if not levels:
        raise BusinessRuleError(_("Aucune règle d'approbation n'est définie."), code="no_rule")
    request.current_level = levels[0].level
    request.updated_by = user
    request.save()
    _notify_level(request)
    return request


def _lock(request: PurchaseRequest) -> None:
    """Verrouille la DA (deux approbations simultanées) et relit l'objet de l'appelant."""
    PurchaseRequest.objects.select_for_update().filter(pk=request.pk).first()
    request.refresh_from_db()


def _decide(request: PurchaseRequest, user, decision: str, comment: str) -> None:
    _ensure(
        request,
        S.SUBMITTED,
        message=_("Cette DA n'attend pas d'approbation."),
        code="not_submitted",
    )
    if not approvals.can_approve(user, request):
        raise PermissionDenied(_("Vous ne pouvez pas approuver cette DA à ce niveau."))
    PurchaseApproval.objects.create(
        purchase_request=request,
        level=request.current_level,
        rule=approvals.current_rule(request),
        approver=user,
        decision=decision,
        decided_at=timezone.now(),
        comment=(comment or "").strip(),
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def approve(request: PurchaseRequest, *, user, comment: str = "") -> PurchaseRequest:
    _lock(request)
    _decide(request, user, ApprovalDecision.APPROVED, comment)
    levels = [rule.level for rule in approvals.required_levels(request)]
    following = [level for level in levels if level > request.current_level]
    if following:
        request.current_level = following[0]
    else:
        request.status = S.APPROVED
    request.updated_by = user
    request.save()
    if following:
        _notify_level(request)
    else:
        notify(
            [request.requested_by],
            "APPROVAL_REQUIRED",
            title=_("DA %(code)s approuvée") % {"code": request.code},
            link=f"/purchasing/requests/{request.pk}",
        )
        _refresh_on_order(request)
    return request


@transaction.atomic
def reject(request: PurchaseRequest, *, user, comment: str) -> PurchaseRequest:
    if not (comment or "").strip():
        raise ValidationError({"comment": [_("Indiquez le motif du rejet.")]})
    _lock(request)
    _decide(request, user, ApprovalDecision.REJECTED, comment)
    request.status = S.REJECTED
    request.updated_by = user
    request.save()
    notify(
        [request.requested_by],
        "APPROVAL_REQUIRED",
        title=_("DA %(code)s rejetée") % {"code": request.code},
        body=comment.strip(),
        link=f"/purchasing/requests/{request.pk}",
    )
    return request


@transaction.atomic
def back_to_draft(request: PurchaseRequest, *, user) -> PurchaseRequest:
    _ensure(
        request,
        S.SUBMITTED,
        message=_("Seule une DA soumise repasse en brouillon."),
        code="not_submitted",
    )
    request.status = S.DRAFT
    request.current_level = 0
    request.approvals.all().delete()  # le circuit recommence à la prochaine soumission
    request.updated_by = user
    request.save()
    return request


@transaction.atomic
def cancel(request: PurchaseRequest, *, user) -> PurchaseRequest:
    _ensure(
        request,
        S.DRAFT,
        S.SUBMITTED,
        S.APPROVED,
        S.REJECTED,
        message=_("Une DA commandée ou annulée ne s'annule plus."),
        code="not_cancellable",
    )
    if request.lines.filter(purchase_order_line__isnull=False).exists():
        raise BusinessRuleError(
            _("Des lignes de cette DA sont sur un BC : annulez le BC ou retirez-en les lignes."),
            code="ordered_lines",
        )
    was_approved = request.status == S.APPROVED
    request.status = S.CANCELLED
    request.updated_by = user
    request.save()
    if was_approved:
        _refresh_on_order(request)
    return request


def latest_for_part(part) -> PurchaseRequest | None:
    """Dernière DA liée à une pièce d'OT (affichée sur la pièce)."""
    return (
        PurchaseRequest.objects.filter(lines__work_order_part=part).order_by("-created_at").first()
    )


def part_need(part) -> tuple:
    """(magasin de destination, besoin non couvert) d'une pièce d'OT : pièce stockée = prévu −
    sorti − réservé − disponible du magasin de la pièce ; non stockée = prévu − utilisé."""
    from apps.work.services import parts_stock

    if parts_stock.is_stocked(part):
        destination = parts_stock.source_warehouse(part)
        if destination is None:
            return None, Decimal(0)
        issued, _cost = parts_stock.issued_net(part)
        reserved = sum(
            (
                row.quantity
                for row in Reservation.objects.filter(
                    work_order_part=part, status=ReservationStatus.ACTIVE
                )
            ),
            Decimal(0),
        )
        # Lecture seule : aucune ligne de stock n'est créée pour calculer un besoin.
        line = ItemStock.objects.filter(item=part.item, warehouse=destination).first()
        available = max(line.qty_available, Decimal(0)) if line is not None else Decimal(0)
        return destination, part.quantity_planned - issued - reserved - available
    return None, part.quantity_planned - part.quantity_used


def has_open_request_for_part(part) -> bool:
    return PurchaseRequest.objects.filter(
        lines__work_order_part=part, status__in=OPEN_STATES
    ).exists()


@transaction.atomic
def from_work_order_part(
    part,
    *,
    user,
    quantity=None,
    origin: str = RequestOrigin.WORK_ORDER,
    preferred_supplier=None,
    justification: str = "",
) -> PurchaseRequest:
    """DA brouillon pour une pièce d'OT : non stockée (livrée à l'OT), ou stockée dont le stock ne
    couvre pas le reste à sortir (livrée au magasin de la pièce, quantité = manque)."""
    from apps.work.services import parts_stock
    from apps.work.services.orders import ensure_editable

    work_order = part.work_order
    ensure_editable(work_order)
    if has_open_request_for_part(part):
        raise BusinessRuleError(
            _("Une DA est déjà ouverte pour cette pièce."), code="already_requested"
        )
    if parts_stock.is_stocked(part) and parts_stock.source_warehouse(part) is None:
        raise BusinessRuleError(_("Aucun magasin pour cette pièce."), code="no_warehouse")
    destination, needed = part_need(part)
    if parts_stock.is_stocked(part) and needed <= 0:
        raise BusinessRuleError(_("Le stock couvre le besoin de cette pièce."), code="covered")
    quantity = Decimal(quantity) if quantity is not None else needed
    if quantity <= 0:
        raise ValidationError({"quantity": [_("Quantité positive attendue.")]})
    moment = work_order.planned_start or work_order.due_date
    return create_request(
        user=user,
        site=work_order.site,
        origin=origin,
        work_order=work_order,
        preferred_supplier=preferred_supplier,
        justification=justification,
        needed_by=timezone.localtime(moment).date() if moment else None,
        lines=[
            {
                "item": part.item,
                "description": part.description,
                "quantity": quantity,
                # Pièce hors catalogue : son coût unitaire saisi sur l'OT sert d'estimation.
                "estimated_unit_price": part.unit_cost if part.item_id is None else None,
                "warehouse": destination,
                "work_order_part": part,
            }
        ],
    )
