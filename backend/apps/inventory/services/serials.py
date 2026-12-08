"""Unités sérialisées (SPEC 3.3, 10.1, lot 20.1, E74).

Seul ce module change l'état d'une unité ; chaque changement écrit un événement du journal.
`stock` l'appelle pour les entrées (`plan_incoming` puis `bring_in`) et les sorties
(`pick_in_stock` puis `take_out`), dans la transaction du mouvement : dans chaque magasin, le
nombre d'unités en stock reste égal au physique."""

import re
from dataclasses import dataclass
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import (
    GONE_STATES,
    Item,
    ItemStock,
    SerialCondition,
    SerialEventType,
    SerialState,
    SerialUnit,
    SerialUnitEvent,
    Tracking,
)

MAX_LENGTH = 60
SERIAL_ISSUE = (
    "Article suivi par n° de série : il sort du stock en étant posé sur un composant "
    "(« Remplacer un composant » dans l'OT)."
)
_SEPARATORS = re.compile(r"[,;\s]+")


def is_serial(item) -> bool:
    return item is not None and item.tracking == Tracking.SERIAL


def _join(numbers) -> str:
    return ", ".join(numbers)


def normalize(numbers, *, field: str = "serial_numbers") -> list[str]:
    """N° saisis (liste, ou texte séparé par virgules, points-virgules, espaces ou retours à la
    ligne) → liste en majuscules ; un n° en double ou trop long est refusé."""
    if numbers is None:
        return []
    parts = _SEPARATORS.split(numbers) if isinstance(numbers, str) else list(numbers)
    cleaned = [str(part).strip().upper() for part in parts if str(part).strip()]
    too_long = [number for number in cleaned if len(number) > MAX_LENGTH]
    if too_long:
        raise ValidationError(
            {field: [_("N° trop long (60 caractères au plus) : %(n)s.") % {"n": _join(too_long)}]}
        )
    seen: set[str] = set()
    doubles = sorted({number for number in cleaned if number in seen or seen.add(number)})
    if doubles:
        raise ValidationError({field: [_("N° en double : %(n)s.") % {"n": _join(doubles)}]})
    return cleaned


def check_quantity(item, quantity) -> Decimal:
    """Quantité d'un mouvement : entière pour un article sérialisé."""
    quantity = Decimal(quantity)
    if is_serial(item) and quantity != quantity.to_integral_value():
        raise ValidationError(
            {"quantity": [_("Article suivi par n° de série : la quantité doit être entière.")]}
        )
    return quantity


def _count(quantity) -> int:
    return int(abs(Decimal(quantity)))


# Journal


def _event(unit, event_type, *, user, at, from_state, warehouse, **context) -> SerialUnitEvent:
    comment = (context.pop("comment", "") or "").strip()[:250]
    return SerialUnitEvent.objects.create(
        unit=unit,
        event_type=event_type,
        at=at or timezone.now(),
        by=user,
        from_state=from_state or "",
        to_state=unit.state,
        warehouse=warehouse,
        comment=comment,
        created_by=user,
        updated_by=user,
        **context,
    )


def transition(
    unit: SerialUnit,
    to_state: str,
    event_type: str,
    *,
    user,
    at=None,
    warehouse=None,
    condition: str | None = None,
    machine=None,
    component=None,
    work_order=None,
    movement=None,
    comment: str = "",
) -> SerialUnit:
    """Change l'état de l'unité et écrit l'événement. `warehouse` : magasin d'arrivée (état « en
    stock », obligatoire) ; pour une sortie, le journal garde le magasin quitté."""
    if to_state == SerialState.IN_STOCK and warehouse is None:
        raise ValueError("Une unité en stock a un magasin.")
    from_state = unit.state
    left = unit.warehouse
    unit.state = to_state
    unit.warehouse = warehouse if to_state == SerialState.IN_STOCK else None
    unit.site_id = _site_of(warehouse, machine) or unit.site_id
    if condition:
        unit.condition = condition
    unit.updated_by = user
    unit.save()
    _event(
        unit,
        event_type,
        user=user,
        at=at,
        from_state=from_state,
        warehouse=warehouse or left,
        machine=machine,
        component=component,
        work_order=work_order,
        movement=movement,
        comment=comment,
    )
    return unit


def _site_of(warehouse, machine):
    if warehouse is not None:
        return warehouse.site_id
    if machine is not None:
        return machine.site_id
    return None


def create_unit(
    item,
    number: str,
    *,
    state: str,
    event_type: str,
    user,
    at=None,
    warehouse=None,
    condition: str = SerialCondition.NEW,
    supplier=None,
    received_on=None,
    movement=None,
    machine=None,
    component=None,
    work_order=None,
    comment: str = "",
    **fields,
) -> SerialUnit:
    unit = SerialUnit.objects.create(
        item=item,
        serial_number=number,
        state=state,
        condition=condition,
        warehouse=warehouse if state == SerialState.IN_STOCK else None,
        site_id=_site_of(warehouse, machine),
        supplier=supplier,
        received_on=received_on,
        created_by=user,
        updated_by=user,
        **fields,
    )
    _event(
        unit,
        event_type,
        user=user,
        at=at,
        from_state="",
        warehouse=warehouse,
        movement=movement,
        machine=machine,
        component=component,
        work_order=work_order,
        comment=comment,
    )
    return unit


def edit(unit: SerialUnit, *, user, **fields) -> SerialUnit:
    """Fiche de l'unité (garantie, remarques) ; journalisée sans changement d'état."""
    allowed = {"warranty_end", "notes"}
    changed = []
    for field, value in fields.items():
        if field not in allowed:
            raise ValueError(f"Champ non modifiable : {field}")
        value = value.strip() if isinstance(value, str) else value
        if getattr(unit, field) != value:
            setattr(unit, field, value)
            changed.append(field)
    if not changed:
        return unit
    unit.updated_by = user
    unit.save(update_fields=[*changed, "updated_by", "updated_at"])
    labels = {"warranty_end": _("fin de garantie"), "notes": _("remarques")}
    _event(
        unit,
        SerialEventType.EDITED,
        user=user,
        at=None,
        from_state=unit.state,
        warehouse=unit.warehouse,
        comment=", ".join(str(labels[field]) for field in changed),
    )
    return unit


# Entrées


@dataclass
class Incoming:
    """N° d'une entrée : unité existante qui revient, ou n° nouveau."""

    item: Item
    numbers: list[str]
    existing: dict[str, SerialUnit]


def plan_incoming(item, numbers, quantity, *, returning_states=frozenset()) -> Incoming:
    """Contrôle les n° d'une entrée de `quantity` unités : un n° par unité, sans doublon ; un n°
    déjà connu n'est accepté que pour une unité dans un des `returning_states`."""
    numbers = normalize(numbers)
    wanted = _count(quantity)
    if len(numbers) != wanted:
        raise ValidationError(
            {
                "serial_numbers": [
                    _("Saisissez un n° de série par unité (%(got)s sur %(wanted)s).")
                    % {"got": len(numbers), "wanted": wanted}
                ]
            }
        )
    existing = {
        unit.serial_number: unit
        for unit in SerialUnit.objects.select_for_update().filter(
            item=item, serial_number__in=numbers
        )
    }
    known = [
        f"{number} ({existing[number].get_state_display().lower()})"
        for number in numbers
        if number in existing and existing[number].state not in returning_states
    ]
    if known:
        raise ValidationError(
            {"serial_numbers": [_("N° déjà connu(s) : %(n)s.") % {"n": _join(known)}]}
        )
    return Incoming(item=item, numbers=numbers, existing=existing)


def bring_in(
    plan: Incoming,
    *,
    warehouse,
    user,
    at,
    movement,
    event_type: str,
    returning_event: str | None = None,
    condition: str = SerialCondition.NEW,
    supplier=None,
    comment: str = "",
) -> list[SerialUnit]:
    """Crée les unités nouvelles et fait revenir les connues, en stock dans `warehouse`, reliées
    au mouvement."""
    units = []
    for number in plan.numbers:
        unit = plan.existing.get(number)
        if unit is None:
            unit = create_unit(
                plan.item,
                number,
                state=SerialState.IN_STOCK,
                event_type=event_type,
                user=user,
                at=at,
                warehouse=warehouse,
                condition=condition,
                supplier=supplier,
                received_on=timezone.localdate(at),
                movement=movement,
                comment=comment,
            )
        else:
            transition(
                unit,
                SerialState.IN_STOCK,
                returning_event or event_type,
                user=user,
                at=at,
                warehouse=warehouse,
                movement=movement,
                comment=comment,
            )
        units.append(unit)
    movement.serial_units.add(*units)
    return units


# Sorties


def _ids(units) -> list:
    return [getattr(unit, "pk", unit) for unit in units or []]


def lock_units(item, units, quantity, *, states, warehouse=None, field="serial_units"):
    """Unités choisies, verrouillées : de cet article, dans un des `states` (et dans `warehouse`
    s'il est donné), autant que la quantité."""
    ids = _ids(units)
    wanted = _count(quantity)
    if not ids:
        raise ValidationError({field: [_("Choisissez les unités (n° de série).")]})
    if len(set(ids)) != len(ids):
        raise ValidationError({field: [_("Une unité est choisie deux fois.")]})
    if len(ids) != wanted:
        raise ValidationError(
            {
                field: [
                    _("Choisissez autant d'unités que la quantité (%(got)s sur %(wanted)s).")
                    % {"got": len(ids), "wanted": wanted}
                ]
            }
        )
    rows = list(SerialUnit.objects.select_for_update().filter(pk__in=ids, item=item).order_by("pk"))
    if len(rows) != len(ids):
        raise ValidationError({field: [_("Unité inconnue pour cet article.")]})
    wrong = [
        f"{unit.serial_number} ({unit.get_state_display().lower()})"
        for unit in rows
        if unit.state not in states
        or (warehouse is not None and unit.warehouse_id != getattr(warehouse, "pk", warehouse))
    ]
    if wrong:
        where = _(" dans ce magasin") if warehouse is not None else ""
        raise ValidationError(
            {
                field: [
                    _("Unité(s) non disponible(s)%(where)s : %(n)s.")
                    % {"where": where, "n": _join(wrong)}
                ]
            }
        )
    return rows


def pick_in_stock(item, warehouse, units, quantity) -> list[SerialUnit]:
    return lock_units(item, units, quantity, states={SerialState.IN_STOCK}, warehouse=warehouse)


def take_out(units, to_state: str, event_type: str, *, user, at, movement, **context):
    for unit in units:
        transition(unit, to_state, event_type, user=user, at=at, movement=movement, **context)
    movement.serial_units.add(*units)
    return units


# Passage au suivi par n° de série


def has_stock_or_units(item) -> bool:
    stocked = ItemStock.objects.filter(item=item, qty_on_hand__gt=0).exists()
    reserved = ItemStock.objects.filter(item=item, qty_reserved__gt=0).exists()
    alive = SerialUnit.objects.filter(item=item).exclude(state__in=GONE_STATES).exists()
    return stocked or reserved or alive


def _generated(item, taken: set[str]):
    rank = 0
    while True:
        rank += 1
        number = f"{item.code}-R{rank:04d}".upper()
        if number not in taken:
            taken.add(number)
            yield number


@transaction.atomic
def convert_to_serial(item, *, user, numbers_by_warehouse: dict | None = None) -> list[SerialUnit]:
    """Reprend le stock existant d'un article non suivi : une unité par pièce en stock, avec les
    n° saisis par magasin, sinon des n° provisoires `<code>-R0001`… (à réétiqueter)."""
    item = Item.objects.select_for_update().get(pk=item.pk)
    if item.tracking == Tracking.SERIAL:
        raise BusinessRuleError(_("Cet article est déjà suivi par n° de série."), code="already")
    lines = list(
        ItemStock.objects.select_for_update()
        .filter(item=item, qty_on_hand__gt=0)
        .select_related("warehouse")
        .order_by("warehouse__code")
    )
    if item.tracking == Tracking.LOT and lines:
        raise BusinessRuleError(
            _("Article suivi par lot : videz son stock avant de le suivre par n° de série."),
            code="lot_stock",
        )
    given = {str(key): value for key, value in (numbers_by_warehouse or {}).items()}
    known = {str(line.warehouse_id) for line in lines}
    unknown = set(given) - known
    if unknown:
        raise ValidationError({"numbers": [_("Magasin sans stock de cet article.")]})
    errors: dict[str, list[str]] = {}
    planned: list[tuple] = []
    all_numbers: list[str] = []
    for line in lines:
        quantity = line.qty_on_hand
        if quantity != quantity.to_integral_value():
            errors[f"numbers.{line.warehouse_id}"] = [
                _("Stock non entier dans %(code)s : ajustez-le d'abord.")
                % {"code": line.warehouse.code}
            ]
            continue
        try:
            numbers = normalize(given.get(str(line.warehouse_id)), field="numbers")
        except ValidationError as error:
            errors[f"numbers.{line.warehouse_id}"] = error.message_dict["numbers"]
            continue
        if len(numbers) > quantity:
            errors[f"numbers.{line.warehouse_id}"] = [
                _("Plus de n° que de pièces en stock (%(qty)s).") % {"qty": int(quantity)}
            ]
            continue
        planned.append((line, numbers, int(quantity)))
        all_numbers.extend(numbers)
    if len(set(all_numbers)) != len(all_numbers):
        errors["numbers"] = [_("Un même n° est donné dans deux magasins.")]
    if errors:
        raise ValidationError(errors)
    existing = set(SerialUnit.objects.filter(item=item).values_list("serial_number", flat=True))
    clash = sorted(set(all_numbers) & existing)
    if clash:
        raise ValidationError({"numbers": [_("N° déjà connu(s) : %(n)s.") % {"n": _join(clash)}]})
    generator = _generated(item, existing | set(all_numbers))
    now = timezone.now()
    units = []
    for line, numbers, quantity in planned:
        numbers = numbers + [next(generator) for _rank in range(quantity - len(numbers))]
        for number in numbers:
            units.append(
                create_unit(
                    item,
                    number,
                    state=SerialState.IN_STOCK,
                    event_type=SerialEventType.CONVERTED,
                    user=user,
                    at=now,
                    warehouse=line.warehouse,
                    condition=SerialCondition.NEW,
                )
            )
    item.tracking = Tracking.SERIAL
    item.updated_by = user
    item.save(update_fields=["tracking", "updated_by", "updated_at"])
    return units


def in_stock_count(item, warehouse) -> int:
    return SerialUnit.objects.filter(
        item=item, warehouse=warehouse, state=SerialState.IN_STOCK
    ).count()
