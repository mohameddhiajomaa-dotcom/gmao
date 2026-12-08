"""Pièces, outillage et sous-traitance d'un OT (SPEC 6). Phase 1 : quantités déclarées, sans
mouvement de stock (2A) ; pièce au coût de référence figé à la première quantité utilisée (Q4)."""

from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import CompanyStatus
from apps.work.models import WorkOrderPart, WorkOrderService, WorkOrderTool
from apps.work.services import costs
from apps.work.services.orders import ensure_editable

__all__ = ["WorkOrderPart", "WorkOrderService", "WorkOrderTool"]

THOUSANDTH = Decimal("0.001")


def _stamp(row, user) -> None:
    if row._state.adding:
        row.created_by = user
    row.updated_by = user


@transaction.atomic
def save_part(part: WorkOrderPart, *, user) -> WorkOrderPart:
    work_order = part.work_order
    ensure_editable(work_order)
    errors: dict[str, list[str]] = {}
    part.description = (part.description or "").strip()
    if part.item_id is None and not part.description:
        errors["description"] = [_("Choisissez un article ou décrivez la pièce.")]
    if part.item_id is not None and part.item.organisation_id != work_order.organisation_id:
        errors["item"] = [_("Article inconnu.")]
    for field in ("quantity_planned", "quantity_used"):
        if getattr(part, field) is None or getattr(part, field) < 0:
            errors[field] = [_("La quantité ne peut pas être négative.")]
    if part.unit_cost is not None and part.unit_cost < 0:
        errors["unit_cost"] = [_("Le coût ne peut pas être négatif.")]
    from apps.work.services import parts_stock

    if parts_stock.is_stocked(part) and part.warehouse_id is None:
        part.warehouse = parts_stock.source_warehouse(part)
    if part.warehouse_id is not None and part.warehouse.site_id != work_order.site_id:
        errors["warehouse"] = [_("Le magasin doit être sur le site de l'OT.")]
    if errors:
        raise ValidationError(errors)
    moved = part.pk is not None and part.stock_movements.exists()
    if part.item_id is not None and part.unit_cost is None and part.quantity_used > 0:
        part.unit_cost = part.item.reference_cost  # figé : le coût de référence peut changer
    part.cost = (
        None
        if part.unit_cost is None
        else (part.quantity_used * part.unit_cost).quantize(THOUSANDTH, rounding=ROUND_HALF_UP)
    )
    _stamp(part, user)
    part.save()
    if moved:  # article sorti du magasin : quantité et coût viennent des mouvements (règle 8)
        parts_stock._sync(part, user=user)
    else:
        costs.refresh(work_order)
    parts_stock.reserve_part(part, user=user)
    return part


@transaction.atomic
def delete_part(part: WorkOrderPart, *, user) -> None:
    from apps.work.services import parts_stock

    work_order = part.work_order
    ensure_editable(work_order)
    if part.stock_movements.exists():
        raise BusinessRuleError(
            _("Cette pièce est sortie du magasin : faites d'abord son retour."), code="issued"
        )
    parts_stock.release_part(part, user=user)
    part.delete()
    costs.refresh(work_order)


@transaction.atomic
def save_tool(tool: WorkOrderTool, *, user) -> WorkOrderTool:
    work_order = tool.work_order
    ensure_editable(work_order)
    errors: dict[str, list[str]] = {}
    if tool.tool.domain != "tool" or tool.tool.organisation_id != work_order.organisation_id:
        errors["tool"] = [_("Choisissez un outil de la liste « Outillage ».")]
    if (tool.quantity or 0) < 1:
        errors["quantity"] = [_("Au moins un.")]
    if errors:
        raise ValidationError(errors)
    _stamp(tool, user)
    tool.save()
    return tool


@transaction.atomic
def delete_tool(tool: WorkOrderTool, *, user) -> None:
    ensure_editable(tool.work_order)
    tool.delete()


@transaction.atomic
def save_service(service: WorkOrderService, *, user) -> WorkOrderService:
    work_order = service.work_order
    ensure_editable(work_order)
    errors: dict[str, list[str]] = {}
    company = service.company
    if company.organisation_id != work_order.organisation_id:
        errors["company"] = [_("Tiers inconnu.")]
    elif company.status == CompanyStatus.BLOCKED:
        errors["company"] = [_("Ce tiers est bloqué.")]
    service.description = (service.description or "").strip()
    if not service.description:
        errors["description"] = [_("Ce champ est obligatoire.")]
    for field in ("estimated_cost", "actual_cost"):
        value = getattr(service, field)
        if value is not None and value < 0:
            errors[field] = [_("Le coût ne peut pas être négatif.")]
    if errors:
        raise ValidationError(errors)
    _stamp(service, user)
    service.save()
    costs.refresh(work_order)
    return service


@transaction.atomic
def delete_service(service: WorkOrderService, *, user) -> None:
    work_order = service.work_order
    ensure_editable(work_order)
    service.delete()
    costs.refresh(work_order)
