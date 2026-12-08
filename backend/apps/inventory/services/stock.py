"""Mouvements de stock (SPEC 10.5, 10.6, règles 7 et 8, conception 02 § 13, E36).

Seul ce module écrit les soldes : chaque opération verrouille la ligne de stock, écrit un mouvement
immuable (quantité signée, coût, solde et CUMP après) et met à jour le solde. CUMP à l'entrée :
`(qté × CUMP + qté entrée × prix) / (qté + qté entrée)` ; sorties, transferts et rebuts au CUMP.

Article suivi par n° de série (lot 20.1, E74) : chaque mouvement porte autant d'unités que sa
quantité, entière ; les entrées reçoivent des n° (`serial_numbers`), les sorties des unités en
stock (`serial_units`). Dans chaque magasin, le nombre d'unités en stock égale le physique."""

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.inventory.models import (
    ItemStock,
    Lot,
    LotStock,
    MovementType,
    SerialCondition,
    SerialEventType,
    SerialState,
    StockMovement,
    StockoutEvent,
    StockPolicy,
    Tracking,
)
from apps.inventory.services import serials

ZERO = Decimal(0)
QTY = Decimal("0.001")
MONEY = Decimal("0.001")
COST = Decimal("0.0001")
RULE_7 = "Imputez la sortie à un OT et une machine, ou à un centre de coût."


def _qty(value) -> Decimal:
    return Decimal(value).quantize(QTY, rounding=ROUND_HALF_UP)


def _money(value) -> Decimal:
    return Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


def _cost(value) -> Decimal:
    return Decimal(value).quantize(COST, rounding=ROUND_HALF_UP)


@dataclass
class IssueResult:
    movements: list = field(default_factory=list)
    served: Decimal = ZERO
    shortfall: Decimal = ZERO
    stockout: StockoutEvent | None = None


# Lignes de stock


def line_for(item, warehouse, *, lock: bool = False) -> ItemStock:
    """Ligne de stock de l'article dans le magasin (créée au besoin)."""
    try:
        with transaction.atomic():
            line, _created = ItemStock.objects.get_or_create(item=item, warehouse=warehouse)
    except IntegrityError:  # créée en même temps par une autre transaction
        line = ItemStock.objects.get(item=item, warehouse=warehouse)
    if lock:
        line = ItemStock.objects.select_for_update().get(pk=line.pk)
    return line


def _check_item(item, warehouse) -> None:
    if item.organisation_id != warehouse.site.organisation_id:
        raise ValidationError({"item": [_("Article inconnu.")]})
    if item.stock_policy == StockPolicy.NON_STOCKED:
        raise ValidationError({"item": [_("Cet article n'est pas stocké.")]})


def _positive(quantity) -> Decimal:
    quantity = _qty(quantity)
    if quantity <= 0:
        raise ValidationError({"quantity": [_("Quantité positive attendue.")]})
    return quantity


def _insufficient(available) -> ValidationError:
    return ValidationError(
        {
            "quantity": [
                _("Stock insuffisant (disponible : %(qty)s).")
                % {"qty": f"{_qty(available).normalize():f}"}
            ]
        }
    )


NOT_SERIAL = "Article non suivi par n° de série."


def _incoming_serials(item, numbers, quantity, returning=frozenset()):
    """Contrôle des n° d'une entrée (article sérialisé), refus de n° pour un autre article."""
    if not serials.is_serial(item):
        if numbers:
            raise ValidationError({"serial_numbers": [_(NOT_SERIAL)]})
        return None
    serials.check_quantity(item, quantity)
    return serials.plan_incoming(item, numbers, quantity, returning_states=returning)


def _outgoing_serials(item, warehouse, units, quantity):
    """Unités d'une sortie non imputée (transfert, ajustement, rebut, retour fournisseur)."""
    if not serials.is_serial(item):
        if units:
            raise ValidationError({"serial_units": [_(NOT_SERIAL)]})
        return None
    serials.check_quantity(item, quantity)
    return serials.pick_in_stock(item, warehouse, units, quantity)


def _check_replenishment(item_stock_id) -> None:
    from apps.purchasing.services.auto_requests import check_line

    check_line(item_stock_id)


def after_change(line: ItemStock) -> None:
    """Après la validation : règles 9 et 10 du réapprovisionnement (lot 11.3). Une erreur du
    contrôle n'annule jamais le mouvement ni la réservation."""
    item_stock_id = line.pk
    transaction.on_commit(lambda: _check_replenishment(item_stock_id), robust=True)


def _record(
    line: ItemStock,
    movement_type: str,
    quantity: Decimal,
    unit_cost: Decimal,
    *,
    user,
    performed_at: datetime | None,
    lot: Lot | None = None,
    **links,
) -> StockMovement:
    """Écrit le mouvement, met à jour le solde (et le lot), le CUMP pour une entrée."""
    unit_cost = _cost(unit_cost)
    before = line.qty_on_hand
    after = before + quantity
    if quantity > 0 and after > 0:  # toute entrée (achat, retour, transfert, ajustement)
        line.average_cost = _cost((before * line.average_cost + quantity * unit_cost) / after)
    line.qty_on_hand = after
    moment = performed_at or timezone.now()
    line.last_movement_at = max(filter(None, [line.last_movement_at, moment]))
    if movement_type == MovementType.ISSUE:
        line.last_issue_at = max(filter(None, [line.last_issue_at, moment]))
    line.save()
    after_change(line)
    if lot is not None:
        lot_line, _created = LotStock.objects.select_for_update().get_or_create(
            lot=lot, item_stock=line
        )
        lot_line.quantity += quantity
        lot_line.save()
    return StockMovement.objects.create(
        item_stock=line,
        movement_type=movement_type,
        quantity=quantity,
        unit_cost=unit_cost,
        total_cost=_money(quantity * unit_cost),
        qty_after=after,
        average_cost_after=line.average_cost,
        lot=lot,
        performed_by=user,
        performed_at=moment,
        created_by=user,
        updated_by=user,
        **links,
    )


# Lots


def _lot_for_receipt(item, lot_number: str, expires_on, moment) -> Lot | None:
    if item.tracking != Tracking.LOT:
        return None
    number = (lot_number or "").strip().upper()
    errors: dict[str, list[str]] = {}
    if not number:
        errors["lot_number"] = [_("Numéro de lot obligatoire pour cet article.")]
    if item.has_expiry and expires_on is None:
        existing = Lot.objects.filter(item=item, number=number).first() if number else None
        if existing is None or existing.expires_on is None:
            errors["expires_on"] = [_("Date de péremption obligatoire pour cet article.")]
    if errors:
        raise ValidationError(errors)
    lot, created = Lot.objects.get_or_create(
        item=item,
        number=number,
        defaults={"expires_on": expires_on, "received_on": timezone.localdate(moment)},
    )
    if not created and expires_on is not None and lot.expires_on is None:
        lot.expires_on = expires_on
        lot.save(update_fields=["expires_on", "updated_at"])
    return lot


def fefo_lots(line: ItemStock, quantity: Decimal) -> list[tuple[Lot, Decimal]]:
    """Lots non périmés, celui qui périme le plus tôt d'abord, jusqu'à `quantity`."""
    today = timezone.localdate()
    rows = (
        LotStock.objects.filter(item_stock=line, quantity__gt=0)
        .select_related("lot")
        .order_by("lot__expires_on", "lot__received_on", "lot__number")
    )
    allocations: list[tuple[Lot, Decimal]] = []
    remaining = quantity
    for row in rows:
        if remaining <= 0:
            break
        if row.lot.is_expired(today):
            continue
        taken = min(row.quantity, remaining)
        allocations.append((row.lot, taken))
        remaining -= taken
    return allocations


def _allocate(
    line: ItemStock, quantity: Decimal, lot: Lot | None, *, allow_expired: bool = False
) -> list[tuple[Lot | None, Decimal]]:
    """Répartit une quantité sortante sur les lots (un lot choisi, sinon FEFO)."""
    if line.item.tracking != Tracking.LOT:
        return [(None, quantity)]
    if lot is not None:
        if lot.item_id != line.item_id:
            raise ValidationError({"lot": [_("Lot inconnu.")]})
        if lot.is_expired() and not allow_expired:
            raise ValidationError({"lot": [_("Lot périmé.")]})
        in_lot = (
            LotStock.objects.filter(lot=lot, item_stock=line)
            .values_list("quantity", flat=True)
            .first()
            or ZERO
        )
        return [(lot, min(quantity, in_lot))] if in_lot > 0 else []
    return list(fefo_lots(line, quantity))


# Entrées


@transaction.atomic
def receive(
    item,
    warehouse,
    quantity,
    unit_cost,
    *,
    user,
    lot_number: str = "",
    expires_on=None,
    performed_at: datetime | None = None,
    comment: str = "",
    serial_numbers=None,
    supplier=None,
    **links,
) -> StockMovement:
    """Entrée en stock (hors commande en phase 2A lot 8 ; réception d'un BC au lot 10). Article
    sérialisé : un n° par unité ; une unité retournée au fournisseur peut revenir."""
    _check_item(item, warehouse)
    quantity = _positive(quantity)
    unit_cost = Decimal(unit_cost)
    if unit_cost < 0:
        raise ValidationError({"unit_cost": [_("Le coût ne peut pas être négatif.")]})
    moment = performed_at or timezone.now()
    lot = _lot_for_receipt(item, lot_number, expires_on, moment)
    line = line_for(item, warehouse, lock=True)
    plan = _incoming_serials(item, serial_numbers, quantity, {SerialState.RETURNED})
    movement = _record(
        line,
        MovementType.RECEIPT,
        quantity,
        unit_cost,
        user=user,
        performed_at=moment,
        lot=lot,
        comment=(comment or "").strip(),
        bin=line.default_bin,
        **links,
    )
    if plan is not None:
        serials.bring_in(
            plan,
            warehouse=warehouse,
            user=user,
            at=moment,
            movement=movement,
            event_type=SerialEventType.RECEIVED,
            supplier=supplier,
            comment=comment,
        )
    return movement


# Sorties


def _check_imputation(work_order, asset, cost_center, warehouse) -> None:
    if cost_center is not None:
        if cost_center.site.organisation_id != warehouse.site.organisation_id:
            raise ValidationError({"cost_center": [_("Centre de coût inconnu.")]})
        return
    if work_order is None or asset is None:
        raise ValidationError({"imputation": [_(RULE_7)]})


@transaction.atomic
def issue(
    item,
    warehouse,
    quantity,
    *,
    user,
    work_order=None,
    work_order_part=None,
    asset=None,
    cost_center=None,
    lot: Lot | None = None,
    performed_at: datetime | None = None,
    reserved_for_this=ZERO,
    comment: str = "",
    serial_units=None,
    mount_on=None,
) -> IssueResult:
    """Sortie imputée (règle 7). Sert ce qui est disponible (plus la réservation de l'appelant,
    `reserved_for_this`) ; le reste devient une rupture. Article sérialisé : seulement pour une
    pose (`mount_on` = (machine, composant)), avec ses unités, en totalité ou pas du tout."""
    _check_item(item, warehouse)
    quantity = _positive(quantity)
    _check_imputation(work_order, asset, cost_center, warehouse)
    if serials.is_serial(item) and (not serial_units or mount_on is None):
        raise ValidationError({"item": [_(serials.SERIAL_ISSUE)]})
    line = line_for(item, warehouse, lock=True)
    units = _outgoing_serials(item, warehouse, serial_units, quantity)
    own_reservation = min(_qty(reserved_for_this or ZERO), line.qty_reserved)
    servable = max(line.qty_available, ZERO) + own_reservation
    wanted = min(quantity, servable)
    if units is not None and wanted < quantity:
        raise _insufficient(servable)
    result = IssueResult()
    moment = performed_at or timezone.now()
    served = ZERO
    for chosen_lot, taken in _allocate(line, wanted, lot) if wanted > 0 else []:
        if taken <= 0:
            continue
        result.movements.append(
            _record(
                line,
                MovementType.ISSUE,
                -taken,
                line.average_cost,
                user=user,
                performed_at=moment,
                lot=chosen_lot,
                work_order=work_order,
                work_order_part=work_order_part,
                asset=asset,
                cost_center=cost_center,
                bin=line.default_bin,
                comment=(comment or "").strip(),
            )
        )
        served += taken
    if units is not None:
        machine, component = mount_on
        serials.take_out(
            units,
            SerialState.MOUNTED,
            SerialEventType.MOUNTED,
            user=user,
            at=moment,
            movement=result.movements[0],
            machine=machine,
            component=component,
            work_order=work_order,
        )
    consumed = min(own_reservation, served)
    if consumed > 0:
        line.qty_reserved -= consumed
        line.save(update_fields=["qty_reserved", "updated_at"])
    result.served = served
    result.shortfall = quantity - served
    if result.shortfall > 0:
        result.stockout = StockoutEvent.objects.create(
            item_stock=line,
            work_order=work_order,
            requested_qty=quantity,
            available_qty=servable,
            occurred_at=moment,
            created_by=user,
            updated_by=user,
        )
    return result


@transaction.atomic
def return_to_stock(
    item,
    warehouse,
    quantity,
    unit_cost,
    *,
    user,
    work_order=None,
    work_order_part=None,
    asset=None,
    cost_center=None,
    lot: Lot | None = None,
    performed_at: datetime | None = None,
    comment: str = "",
    serial_units=None,
    condition: str | None = None,
) -> StockMovement:
    """Retour en stock d'une pièce sortie, au coût de sa sortie (E36) ; il entre dans le CUMP.
    Article sérialisé : unités déposées (état « déposée »), qui reviennent d'occasion."""
    _check_item(item, warehouse)
    quantity = _positive(quantity)
    if item.tracking == Tracking.LOT and lot is None:
        raise ValidationError({"lot": [_("Indiquez le lot retourné.")]})
    if not serials.is_serial(item) and serial_units:
        raise ValidationError({"serial_units": [_(NOT_SERIAL)]})
    line = line_for(item, warehouse, lock=True)
    units = None
    if serials.is_serial(item):
        serials.check_quantity(item, quantity)
        units = serials.lock_units(item, serial_units, quantity, states={SerialState.REMOVED})
    moment = performed_at or timezone.now()
    movement = _record(
        line,
        MovementType.RETURN,
        quantity,
        Decimal(unit_cost),
        user=user,
        performed_at=moment,
        lot=lot,
        work_order=work_order,
        work_order_part=work_order_part,
        asset=asset,
        cost_center=cost_center,
        bin=line.default_bin,
        comment=(comment or "").strip(),
    )
    for unit in units or []:
        serials.transition(
            unit,
            SerialState.IN_STOCK,
            SerialEventType.RETURNED_TO_STOCK,
            user=user,
            at=moment,
            warehouse=warehouse,
            condition=condition or SerialCondition.USED,
            movement=movement,
            work_order=work_order,
            comment=comment,
        )
    if units:
        movement.serial_units.add(*units)
    return movement


def _outgoing(line: ItemStock, quantity: Decimal, lot: Lot | None, *, inventory: bool = False):
    """Contrôle une sortie non imputée (transfert, ajustement négatif, rebut) : jamais plus que
    le disponible ; répartit sur les lots. Un manque d'inventaire (`inventory`) se contrôle sur le
    physique, pas sur le disponible, et peut porter sur un lot périmé."""
    limit = line.qty_on_hand if inventory else line.qty_available
    if quantity > limit:
        raise _insufficient(limit)
    allocations = _allocate(line, quantity, lot, allow_expired=inventory)
    if sum((taken for _lot, taken in allocations), ZERO) < quantity:
        raise _insufficient(sum((taken for _lot, taken in allocations), ZERO))
    return allocations


@transaction.atomic
def transfer(
    item,
    source,
    target,
    quantity,
    *,
    user,
    lot: Lot | None = None,
    performed_at=None,
    serial_units=None,
):
    """Transfert entre magasins : départ au CUMP de la source, arrivée au même coût ; un
    article sérialisé emporte ses unités."""
    _check_item(item, source)
    _check_item(item, target)
    quantity = _positive(quantity)
    if source.pk == target.pk:
        raise ValidationError({"target": [_("Choisissez un autre magasin.")]})
    # Verrouillage dans un ordre stable (pas d'interblocage entre deux transferts croisés).
    first, second = sorted([source, target], key=lambda warehouse: str(warehouse.pk))
    lines = {
        first.pk: line_for(item, first, lock=True),
        second.pk: line_for(item, second, lock=True),
    }
    origin, destination = lines[source.pk], lines[target.pk]
    units = _outgoing_serials(item, source, serial_units, quantity)
    allocations = _outgoing(origin, quantity, lot)
    group = uuid.uuid4()
    moment = performed_at or timezone.now()
    cost = origin.average_cost
    outs, ins = [], []
    for chosen_lot, taken in allocations:
        outs.append(
            _record(
                origin,
                MovementType.TRANSFER_OUT,
                -taken,
                cost,
                user=user,
                performed_at=moment,
                lot=chosen_lot,
                transfer_group=group,
            )
        )
        ins.append(
            _record(
                destination,
                MovementType.TRANSFER_IN,
                taken,
                cost,
                user=user,
                performed_at=moment,
                lot=chosen_lot,
                transfer_group=group,
                bin=destination.default_bin,
            )
        )
    for unit in units or []:
        serials.transition(
            unit,
            SerialState.IN_STOCK,
            SerialEventType.TRANSFERRED,
            user=user,
            at=moment,
            warehouse=target,
            movement=ins[0],
            comment=f"{source.code} → {target.code}",
        )
    if units:
        outs[0].serial_units.add(*units)
        ins[0].serial_units.add(*units)
    if len(outs) == 1:
        return outs[0], ins[0]
    return outs, ins


@transaction.atomic
def adjust(
    item,
    warehouse,
    delta,
    *,
    user,
    comment: str,
    lot: Lot | None = None,
    performed_at=None,
    allow_reserved: bool = False,
    serial_units=None,
    serial_numbers=None,
):
    """Ajustement (écart constaté) ; positif au CUMP, ou au coût de référence s'il est nul.
    `allow_reserved` (inventaire, lot 11.2) : un manque peut faire descendre le physique sous le
    réservé, jamais sous zéro. Article sérialisé : un manque rend ses unités introuvables ; un
    surplus donne ses n° (unité introuvable retrouvée, ou nouvelle unité d'occasion)."""
    _check_item(item, warehouse)
    delta = _qty(delta)
    errors: dict[str, list[str]] = {}
    if delta == 0:
        errors["quantity"] = [_("Indiquez un écart non nul.")]
    if not (comment or "").strip():
        errors["comment"] = [_("Ce champ est obligatoire.")]
    if errors:
        raise ValidationError(errors)
    line = line_for(item, warehouse, lock=True)
    moment = performed_at or timezone.now()
    if delta > 0:
        if item.tracking == Tracking.LOT and lot is None:
            raise ValidationError({"lot": [_("Indiquez le lot.")]})
        if serial_units:
            raise ValidationError(
                {"serial_units": [_("Un surplus se déclare par ses n° de série.")]}
            )
        plan = _incoming_serials(item, serial_numbers, delta, {SerialState.MISSING})
        cost = line.average_cost if line.average_cost > 0 else (item.reference_cost or ZERO)
        movement = _record(
            line,
            MovementType.ADJUSTMENT,
            delta,
            cost,
            user=user,
            performed_at=moment,
            lot=lot,
            comment=comment.strip(),
        )
        if plan is not None:
            serials.bring_in(
                plan,
                warehouse=warehouse,
                user=user,
                at=moment,
                movement=movement,
                event_type=SerialEventType.FOUND,
                condition=SerialCondition.USED,
                comment=comment,
            )
        return movement
    if serial_numbers:
        raise ValidationError({"serial_numbers": [_("Un manque se déclare par ses unités.")]})
    units = _outgoing_serials(item, warehouse, serial_units, -delta)
    movements = [
        _record(
            line,
            MovementType.ADJUSTMENT,
            -taken,
            line.average_cost,
            user=user,
            performed_at=moment,
            lot=chosen_lot,
            comment=comment.strip(),
        )
        for chosen_lot, taken in _outgoing(line, -delta, lot, inventory=allow_reserved)
    ]
    if units is not None:
        serials.take_out(
            units,
            SerialState.MISSING,
            SerialEventType.MISSING,
            user=user,
            at=moment,
            movement=movements[0],
            comment=comment,
        )
    return movements[0] if len(movements) == 1 else movements


@transaction.atomic
def scrap(
    item,
    warehouse,
    quantity,
    *,
    user,
    reason,
    lot: Lot | None = None,
    comment="",
    performed_at=None,
    serial_units=None,
):
    """Mise au rebut, avec un motif de la liste « Motifs de mise au rebut » ; un article
    sérialisé y met ses unités."""
    _check_item(item, warehouse)
    quantity = _positive(quantity)
    if reason is None:
        raise ValidationError({"reason": [_("Motif obligatoire.")]})
    if reason.domain != "scrap_reason" or reason.organisation_id != item.organisation_id:
        raise ValidationError({"reason": [_("Motif inconnu.")]})
    line = line_for(item, warehouse, lock=True)
    units = _outgoing_serials(item, warehouse, serial_units, quantity)
    moment = performed_at or timezone.now()
    movements = [
        _record(
            line,
            MovementType.SCRAP,
            -taken,
            line.average_cost,
            user=user,
            performed_at=moment,
            lot=chosen_lot,
            reason=reason,
            comment=(comment or "").strip(),
        )
        for chosen_lot, taken in _outgoing(line, quantity, lot)
    ]
    if units is not None:
        serials.take_out(
            units,
            SerialState.SCRAPPED,
            SerialEventType.SCRAPPED,
            user=user,
            at=moment,
            movement=movements[0],
            comment=" — ".join(part for part in (str(reason), (comment or "").strip()) if part),
        )
    return movements[0] if len(movements) == 1 else movements


@transaction.atomic
def return_to_supplier(
    item,
    warehouse,
    quantity,
    *,
    user,
    lot: Lot | None = None,
    comment: str = "",
    performed_at=None,
    serial_units=None,
) -> list[StockMovement]:
    """Retour d'une marchandise non conforme au fournisseur (lot 10.1) : sortie au CUMP, jamais
    plus que le disponible ; pour un article suivi par lot, depuis le lot reçu."""
    _check_item(item, warehouse)
    quantity = _positive(quantity)
    line = line_for(item, warehouse, lock=True)
    units = _outgoing_serials(item, warehouse, serial_units, quantity)
    moment = performed_at or timezone.now()
    movements = [
        _record(
            line,
            MovementType.RETURN_TO_SUPPLIER,
            -taken,
            line.average_cost,
            user=user,
            performed_at=moment,
            lot=chosen_lot,
            comment=(comment or "").strip(),
        )
        for chosen_lot, taken in _outgoing(line, quantity, lot)
    ]
    if units is not None:
        serials.take_out(
            units,
            SerialState.RETURNED,
            SerialEventType.RETURNED_TO_SUPPLIER,
            user=user,
            at=moment,
            movement=movements[0],
            comment=comment,
        )
    return movements


# Réparations (lot 20.2, E75) : une unité en stock part en réparation, ou en revient, au CUMP ;
# le coût de la réparation reste sur la réparation (Q14).


@transaction.atomic
def send_to_repair(item, warehouse, *, unit, user, performed_at=None, comment: str = ""):
    """Sortie d'une unité en stock vers la réparation, au CUMP, dans la limite du disponible."""
    _check_item(item, warehouse)
    line = line_for(item, warehouse, lock=True)
    [unit] = serials.pick_in_stock(item, warehouse, [unit], 1)
    _outgoing(line, Decimal(1), None)
    moment = performed_at or timezone.now()
    movement = _record(
        line,
        MovementType.SENT_TO_REPAIR,
        Decimal(-1),
        line.average_cost,
        user=user,
        performed_at=moment,
        comment=(comment or "").strip(),
    )
    serials.take_out(
        [unit],
        SerialState.IN_REPAIR,
        SerialEventType.SENT_TO_REPAIR,
        user=user,
        at=moment,
        movement=movement,
        comment=comment,
    )
    return movement


@transaction.atomic
def return_from_repair(
    item,
    warehouse,
    *,
    unit,
    user,
    condition: str = SerialCondition.REPAIRED,
    performed_at=None,
    comment: str = "",
    reset_usage: bool = True,
):
    """Retour en stock d'une unité en réparation, au CUMP du magasin (au coût de référence si
    le CUMP est nul) ; une unité réparée repart d'un usage nul depuis réparation."""
    _check_item(item, warehouse)
    line = line_for(item, warehouse, lock=True)
    [unit] = serials.lock_units(item, [unit], 1, states={SerialState.IN_REPAIR})
    cost = line.average_cost if line.average_cost > 0 else (item.reference_cost or ZERO)
    moment = performed_at or timezone.now()
    movement = _record(
        line,
        MovementType.RETURN_FROM_REPAIR,
        Decimal(1),
        cost,
        user=user,
        performed_at=moment,
        comment=(comment or "").strip(),
        bin=line.default_bin,
    )
    serials.transition(
        unit,
        SerialState.IN_STOCK,
        SerialEventType.BACK_FROM_REPAIR,
        user=user,
        at=moment,
        warehouse=warehouse,
        condition=condition,
        movement=movement,
        comment=comment,
    )
    if reset_usage:
        unit.usage_since_repair = 0
        unit.save(update_fields=["usage_since_repair", "updated_at"])
    movement.serial_units.add(unit)
    return movement
