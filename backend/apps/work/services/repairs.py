"""Réparations des unités sérialisées (SPEC 3.3, lot 20.2, E75).

Envoi : une unité déposée (ou en stock : mouvement « envoi en réparation » au CUMP) passe « en
réparation » ; interne → OT « Réparation de pièce » ; externe → BC brouillon au réparateur.
Retour : réparée → en stock au CUMP (« retour de réparation »), usage depuis réparation à zéro ;
non réparée → de nouveau déposée ; rebut → au rebut. Le coût reste sur la réparation (Q14).
`ItemStock.qty_in_repair` compte les unités en réparation par magasin de retour."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import AssetStatus, MountingHistory
from apps.common.exceptions import BusinessRuleError
from apps.core.models import LookupValue
from apps.core.models.numbering import ObjectType
from apps.core.services.numbering import next_code
from apps.inventory.models import (
    ItemStock,
    SerialCondition,
    SerialEventType,
    SerialState,
    SerialUnit,
)
from apps.inventory.services import serials, stock
from apps.work.models import (
    BaseState,
    ComponentRepair,
    RepairResult,
    RepairStatus,
    RepairType,
    WorkOrderStatus,
)

ZERO = Decimal(0)
SENDABLE = (SerialState.REMOVED, SerialState.IN_STOCK)
STARTED = (BaseState.IN_PROGRESS, BaseState.COMPLETED, BaseState.CLOSED)
FINISHED = (BaseState.COMPLETED, BaseState.CLOSED)


def refresh_in_repair(item, warehouse) -> None:
    """Unités en réparation qui reviendront dans ce magasin."""
    count = ComponentRepair.objects.filter(
        status=RepairStatus.IN_REPAIR, warehouse=warehouse, serial_unit__item=item
    ).count()
    if not count and not ItemStock.objects.filter(item=item, warehouse=warehouse).exists():
        return
    line = stock.line_for(item, warehouse, lock=True)
    if line.qty_in_repair != count:
        line.qty_in_repair = count
        line.save(update_fields=["qty_in_repair", "updated_at"])


def _repair_type(organisation):
    return (
        LookupValue.objects.filter(
            organisation=organisation,
            domain="wo_type",
            system_category="REPAIR",
            is_active=True,
            deleted_at__isnull=True,
        )
        .order_by("rank")
        .first()
    )


def _work_order(repair: ComponentRepair, *, user):
    """OT « Réparation de pièce » : sur le composant d'où l'unité a été déposée (sa dernière
    pose), sinon sur l'emplacement racine du site du magasin de retour."""
    from apps.locations.models import Location
    from apps.work.services import orders

    wo_type = _repair_type(repair.organisation)
    if wo_type is None:
        raise BusinessRuleError(_("Type d'OT « Réparation de pièce » introuvable."), code="type")
    unit = repair.serial_unit
    last = (
        MountingHistory.objects.filter(serial_unit=unit)
        .select_related("asset")
        .order_by("-removed_at")
        .first()
    )
    source = repair.removal or last
    component = source.asset if source is not None else None
    if component is not None and (
        component.deleted_at is not None or component.status == AssetStatus.DECOMMISSIONED
    ):
        component = None
    location = None
    if component is None:
        location = (
            Location.objects.filter(site=repair.site, parent__isnull=True, deleted_at__isnull=True)
            .order_by("path")
            .first()
        )
        if location is None:
            raise ValidationError({"warehouse": [_("Aucun emplacement sur ce site.")]})
    return orders.create_work_order(
        user=user,
        title=_("Réparation %(item)s n° %(serial)s")
        % {"item": unit.item.name, "serial": unit.serial_number},
        wo_type=wo_type,
        asset=component,
        location=location,
        description="\n".join(
            part
            for part in (
                _("Réparation %(code)s, unité %(serial)s (%(item)s).")
                % {"code": repair.code, "serial": unit.serial_number, "item": unit.item.code},
                repair.failure_description,
            )
            if part
        ),
    )


def _check_send(unit, repair_type, warehouse, repairer, organisation_id) -> None:
    errors: dict[str, list[str]] = {}
    if unit.state not in SENDABLE:
        errors["serial_unit"] = [_("Seule une unité déposée ou en stock part en réparation.")]
    if repair_type not in RepairType.values:
        errors["repair_type"] = [_("Choisissez une réparation interne ou externe.")]
    if warehouse is None or warehouse.site.organisation_id != organisation_id:
        errors["warehouse"] = [_("Choisissez le magasin de retour.")]
    if repair_type == RepairType.EXTERNAL and (
        repairer is None or repairer.organisation_id != organisation_id
    ):
        errors["repairer"] = [_("Choisissez le réparateur.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def send(
    unit: SerialUnit,
    *,
    user,
    repair_type: str,
    warehouse=None,
    repairer=None,
    expected_return_on=None,
    failure_description: str = "",
    unit_price=None,
) -> ComponentRepair:
    from apps.purchasing.services import repair_orders

    unit = SerialUnit.objects.select_for_update(of=("self",)).select_related("item").get(pk=unit.pk)
    organisation = unit.item.organisation
    if warehouse is None:  # défaut : son magasin, sinon le magasin principal de son site
        from apps.inventory.models import Warehouse

        warehouse = unit.warehouse or (
            Warehouse.objects.filter(site_id=unit.site_id, is_default=True).first()
            if unit.site_id
            else None
        )
    _check_send(unit, repair_type, warehouse, repairer, organisation.pk)
    if ComponentRepair.objects.filter(serial_unit=unit, status=RepairStatus.IN_REPAIR).exists():
        raise BusinessRuleError(_("Cette unité est déjà en réparation."), code="in_repair")
    removal = (
        MountingHistory.objects.filter(serial_unit=unit, removed_at__isnull=False)
        .select_related("asset")
        .order_by("-removed_at")
        .first()
    )
    now = timezone.now()
    site = warehouse.site
    code = next_code(organisation.pk, ObjectType.REPAIR, site=site)
    origin = unit.state
    if origin == SerialState.IN_STOCK:
        stock.send_to_repair(
            unit.item, unit.warehouse, unit=unit, user=user, performed_at=now, comment=code
        )
    else:
        serials.transition(
            unit,
            SerialState.IN_REPAIR,
            SerialEventType.SENT_TO_REPAIR,
            user=user,
            at=now,
            comment=code,
        )
    repair = ComponentRepair.objects.create(
        organisation=organisation,
        site=site,
        code=code,
        serial_unit=unit,
        removal=removal if origin == SerialState.REMOVED else None,
        repair_type=repair_type,
        origin_state=origin,
        repairer=repairer if repair_type == RepairType.EXTERNAL else None,
        warehouse=warehouse,
        sent_at=now,
        expected_return_on=expected_return_on,
        failure_description=(failure_description or "").strip(),
        created_by=user,
        updated_by=user,
    )
    if repair_type == RepairType.INTERNAL:
        repair.work_order = _work_order(repair, user=user)
    else:
        repair.purchase_order_line = repair_orders.create_for(
            repair, supplier=repairer, unit_price=unit_price, user=user
        )
    repair.save(update_fields=["work_order", "purchase_order_line", "updated_at"])
    refresh_in_repair(unit.item, warehouse)
    return repair


def _locked(repair: ComponentRepair) -> ComponentRepair:
    repair = (
        ComponentRepair.objects.select_for_update(of=("self",))
        .select_related("serial_unit__item", "warehouse__site", "work_order")
        .get(pk=repair.pk)
    )
    if repair.status != RepairStatus.IN_REPAIR:
        raise BusinessRuleError(_("Cette réparation est déjà close."), code="closed")
    return repair


def _finish(repair, *, user, result, cost, warehouse, diagnosis, at):
    """Fait revenir l'unité selon le résultat et clôt la réparation ; rend le mouvement d'un
    retour en stock (sinon None)."""
    unit = repair.serial_unit
    movement = None
    if result == RepairResult.REPAIRED:
        movement = stock.return_from_repair(
            unit.item,
            warehouse,
            unit=unit,
            user=user,
            condition=SerialCondition.REPAIRED,
            performed_at=at,
            comment=repair.code,
        )
    else:
        unit = SerialUnit.objects.select_for_update().get(pk=unit.pk)
        serials.transition(
            unit,
            SerialState.REMOVED if result == RepairResult.UNREPAIRED else SerialState.SCRAPPED,
            SerialEventType.BACK_FROM_REPAIR
            if result == RepairResult.UNREPAIRED
            else SerialEventType.SCRAPPED,
            user=user,
            at=at,
            comment=" — ".join(part for part in (repair.code, (diagnosis or "").strip()) if part),
        )
    previous = repair.warehouse
    repair.status = RepairStatus.CLOSED
    repair.result = result
    repair.cost = None if cost is None else Decimal(cost).quantize(Decimal("0.001"))
    repair.returned_at = at
    repair.warehouse = warehouse
    if diagnosis:
        repair.diagnosis = diagnosis.strip()
    repair.updated_by = user
    repair.save()
    refresh_in_repair(unit.item, previous)
    if previous.pk != warehouse.pk:
        refresh_in_repair(unit.item, warehouse)
    return movement


@transaction.atomic
def close(
    repair: ComponentRepair,
    *,
    user,
    result: str,
    cost=None,
    warehouse=None,
    diagnosis: str = "",
) -> ComponentRepair:
    """Retour de réparation. Externe « réparée » : réception de la ligne du BC envoyé (le prix
    de la ligne en TND devient le coût, sauf coût saisi)."""
    from apps.purchasing.models import OPEN_ORDER_STATES
    from apps.purchasing.services import receipts

    repair = _locked(repair)
    if result not in RepairResult.values:
        raise ValidationError({"result": [_("Choisissez le résultat de la réparation.")]})
    warehouse = warehouse or repair.warehouse
    if warehouse.site.organisation_id != repair.organisation_id:
        raise ValidationError({"warehouse": [_("Magasin inconnu.")]})
    if cost is not None and Decimal(cost) < 0:
        raise ValidationError({"cost": [_("Le coût ne peut pas être négatif.")]})
    now = timezone.now()
    if repair.repair_type == RepairType.INTERNAL:
        work_order = repair.work_order
        if work_order is not None and work_order.base_state not in FINISHED:
            raise BusinessRuleError(
                _("Terminez d'abord l'OT de réparation %(code)s.") % {"code": work_order.code},
                code="work_order_open",
            )
        if cost is None and work_order is not None:
            cost = work_order.total_cost
    else:
        line = repair.purchase_order_line
        order = line.purchase_order if line is not None else None
        if order is not None and order.status not in OPEN_ORDER_STATES:
            if order.status == "DRAFT":
                raise BusinessRuleError(
                    _("Envoyez d'abord le BC de réparation %(code)s.") % {"code": order.code},
                    code="order_draft",
                )
        if (
            result == RepairResult.REPAIRED
            and line is not None
            and order.status in OPEN_ORDER_STATES
            and line.quantity_received < line.quantity_ordered
        ):
            previous = repair.warehouse
            if warehouse.pk != repair.warehouse_id:
                ComponentRepair.objects.filter(pk=repair.pk).update(warehouse=warehouse)
                line.warehouse = warehouse
                line.save(update_fields=["warehouse", "updated_at"])
            receipts.receive(
                order,
                user=user,
                lines=[
                    {
                        "line": line,
                        "quantity_received": Decimal(1),
                        "quantity_accepted": Decimal(1),
                    }
                ],
                received_at=now,
                comment=repair.code,
            )
            repair.refresh_from_db()
            if previous.pk != warehouse.pk:
                refresh_in_repair(repair.serial_unit.item, previous)
            if cost is not None or diagnosis:
                repair.cost = repair.cost if cost is None else Decimal(cost)
                repair.diagnosis = (diagnosis or repair.diagnosis).strip()
                repair.save(update_fields=["cost", "diagnosis", "updated_at"])
            return repair
        if cost is None and line is not None:
            from apps.purchasing.services.orders import unit_cost_tnd

            cost = unit_cost_tnd(order, line.unit_price)
    _finish(
        repair,
        user=user,
        result=result,
        cost=cost,
        warehouse=warehouse,
        diagnosis=diagnosis,
        at=now,
    )
    return repair


def receive_external(line, *, user, at, cost):
    """Réception de la ligne d'un BC de réparation (appelée par `receipts.receive` et la
    dérogation d'une non-conformité) : l'unité revient réparée, au CUMP ; rend le mouvement."""
    repair = ComponentRepair.objects.filter(purchase_order_line=line).first()
    repair = _locked(repair)
    return _finish(
        repair,
        user=user,
        result=RepairResult.REPAIRED,
        cost=cost,
        warehouse=line.warehouse or repair.warehouse,
        diagnosis="",
        at=at,
    )


def repair_of_line(line) -> ComponentRepair | None:
    if line is None or line.pk is None:
        return None
    return ComponentRepair.objects.filter(purchase_order_line=line).first()


@transaction.atomic
def cancel(repair: ComponentRepair, *, user, comment: str = "") -> ComponentRepair:
    """Annulation avant le démarrage de l'OT, ou tant que rien n'est reçu du BC : l'unité
    retrouve son état d'avant l'envoi."""
    from apps.purchasing.services import orders as purchase_orders
    from apps.work.services import workflow

    repair = _locked(repair)
    now = timezone.now()
    reason = (comment or "").strip() or _("Réparation %(code)s annulée.") % {"code": repair.code}
    if repair.repair_type == RepairType.INTERNAL and repair.work_order is not None:
        work_order = repair.work_order
        if work_order.base_state in STARTED:
            raise BusinessRuleError(
                _("L'OT de réparation est commencé : terminez la réparation."),
                code="work_order_started",
            )
        if work_order.base_state != BaseState.CANCELLED:
            target = WorkOrderStatus.objects.filter(
                organisation_id=repair.organisation_id,
                base_state=BaseState.CANCELLED,
                is_active=True,
            ).first()
            if target is None:
                raise BusinessRuleError(_("Statut « Annulé » introuvable."), code="status")
            workflow.apply_transition(work_order, to_status=target, user=user, comment=reason)
    elif repair.purchase_order_line is not None:
        order = repair.purchase_order_line.purchase_order
        if order.status not in ("CANCELLED",):
            purchase_orders.cancel(order, user=user, reason=reason)
    unit = repair.serial_unit
    if repair.origin_state == SerialState.IN_STOCK:
        stock.return_from_repair(
            unit.item,
            repair.warehouse,
            unit=unit,
            user=user,
            condition=unit.condition,
            performed_at=now,
            comment=reason,
            reset_usage=False,
        )
    else:
        unit = SerialUnit.objects.select_for_update().get(pk=unit.pk)
        serials.transition(
            unit,
            SerialState.REMOVED,
            SerialEventType.BACK_FROM_REPAIR,
            user=user,
            at=now,
            comment=reason,
        )
    repair.status = RepairStatus.CANCELLED
    repair.returned_at = now
    repair.updated_by = user
    repair.save(update_fields=["status", "returned_at", "updated_by", "updated_at"])
    refresh_in_repair(unit.item, repair.warehouse)
    return repair
