"""Inventaires (SPEC 10.6, lot 11.2, E41).

Trois modes : tournant (lignes dues d'après la fréquence de comptage de chaque article), annuel
(tout le magasin) et à la demande (sélection). Une ligne de stock n'est jamais dans deux
inventaires ouverts. Le comptage est à l'aveugle et à chaud : la quantité attendue est figée à la
saisie du comptage ; les écarts validés sont ajustés au CUMP par `services.stock`, seul écrivain
du stock."""

from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models.numbering import ObjectType
from apps.core.services.numbering import next_code
from apps.inventory.models import (
    OPEN_STATUSES,
    CountMode,
    CountStatus,
    ItemStock,
    LotStock,
    SerialState,
    SerialUnit,
    StockCount,
    StockCountLine,
    StockPolicy,
    Tracking,
    Warehouse,
)
from apps.inventory.services import serials, stock
from apps.inventory.services.classification import effective_count_days

CYCLE_LIMIT = 50
SELECTION_KEYS = ("items", "categories", "bins", "importance", "segments", "fsn")


def _candidates(warehouse) -> QuerySet[ItemStock]:
    """Lignes de stock d'articles stockés du magasin, hors lignes d'un inventaire ouvert."""
    busy = StockCountLine.objects.filter(
        stock_count__warehouse=warehouse, stock_count__status__in=OPEN_STATUSES
    ).values("item_stock_id")
    return (
        ItemStock.objects.filter(
            warehouse=warehouse,
            item__deleted_at__isnull=True,
            item__stock_policy=StockPolicy.STOCKED,
        )
        .exclude(pk__in=busy)
        .select_related("item", "item__classification", "default_bin")
        .order_by("item__code")
    )


def due_lines(warehouse, *, today: date | None = None) -> list[ItemStock]:
    """Lignes dont le dernier comptage est plus vieux que la fréquence de l'article (ou qui
    n'ont jamais été comptées), les plus en retard d'abord."""
    today = today or timezone.localdate()
    rows = []
    for line in _candidates(warehouse):
        days = effective_count_days(line.item)
        if line.last_counted_on is None:
            rows.append(((0, 0), line))
            continue
        age = (today - line.last_counted_on).days
        if age >= days:
            rows.append(((1, -(age - days)), line))
    rows.sort(key=lambda row: (row[0], row[1].item.code))
    return [line for _key, line in rows]


def _ids(values) -> list[str]:
    if values in (None, ""):
        return []
    if not isinstance(values, (list, tuple)):
        values = [values]
    return [str(value) for value in values if str(value).strip()]


def normalize_selection(selection: dict | None) -> dict:
    """Critères non vides d'un inventaire à la demande, en listes de chaînes."""
    selection = selection or {}
    unknown = set(selection) - set(SELECTION_KEYS)
    if unknown:
        raise ValidationError(
            {"selection": [_("Critère inconnu : %s.") % ", ".join(sorted(unknown))]}
        )
    return {key: _ids(selection.get(key)) for key in SELECTION_KEYS if _ids(selection.get(key))}


def select_lines(
    warehouse,
    *,
    items=None,
    categories=None,
    bins=None,
    importance=None,
    segments=None,
    fsn=None,
) -> list[ItemStock]:
    """Lignes d'une sélection (critères combinés en « et » ; une famille inclut ses
    sous-familles), hors lignes déjà dans un inventaire ouvert."""
    query = _candidates(warehouse)
    if items := _ids(items):
        query = query.filter(item_id__in=items)
    if categories := _ids(categories):
        query = query.filter(
            Q(item__category_id__in=categories) | Q(item__category__parent_id__in=categories)
        )
    if bins := _ids(bins):
        query = query.filter(default_bin_id__in=bins)
    if importance := _ids(importance):
        query = query.filter(item__classification__importance__in=importance)
    if segments := _ids(segments):
        query = query.filter(item__classification__segment__in=segments)
    if fsn := _ids(fsn):
        query = query.filter(item__classification__fsn__in=fsn)
    return list(query)


def _lines_for(warehouse, mode: str, selection: dict, limit: int) -> list[ItemStock]:
    if mode == CountMode.CYCLE:
        return due_lines(warehouse)[:limit]
    if mode == CountMode.ANNUAL:
        return list(_candidates(warehouse))
    if not selection:
        raise BusinessRuleError(
            _("Choisissez au moins un critère (articles, familles, emplacements, classe…)."),
            code="empty_selection",
        )
    return select_lines(warehouse, **selection)


def _expand(lines: list[ItemStock]) -> list[tuple[ItemStock, object]]:
    """Une ligne par lot en stock pour un article suivi par lot (une ligne sans lot s'il n'en a
    aucun : le comptage confirme alors le stock vide)."""
    lots: dict = {}
    tracked = [line.pk for line in lines if line.item.tracking == Tracking.LOT]
    for row in (
        LotStock.objects.filter(item_stock_id__in=tracked, quantity__gt=0)
        .select_related("lot")
        .order_by("lot__expires_on", "lot__number")
    ):
        lots.setdefault(row.item_stock_id, []).append(row.lot)
    result = []
    for line in lines:
        if line.item.tracking == Tracking.LOT and lots.get(line.pk):
            result.extend((line, lot) for lot in lots[line.pk])
        else:
            result.append((line, None))
    return result


def plan_lines(warehouse, *, mode: str, selection=None, limit: int = CYCLE_LIMIT):
    """Lignes (ligne de stock, lot) qu'un inventaire prendrait, sans le créer (aperçu)."""
    if mode not in CountMode.values:
        raise ValidationError({"mode": [_("Mode inconnu.")]})
    selection = normalize_selection(selection) if mode == CountMode.ON_DEMAND else {}
    return selection, _expand(_lines_for(warehouse, mode, selection, limit))


@transaction.atomic
def create_count(
    warehouse,
    *,
    user,
    mode: str,
    planned_on: date | None = None,
    selection: dict | None = None,
    limit: int = CYCLE_LIMIT,
) -> StockCount:
    # Le verrou du magasin sérialise les créations : une ligne n'entre jamais dans deux
    # inventaires ouverts.
    warehouse = Warehouse.objects.select_for_update().select_related("site").get(pk=warehouse.pk)
    if (
        mode == CountMode.ANNUAL
        and StockCount.objects.filter(
            warehouse=warehouse, mode=CountMode.ANNUAL, status__in=OPEN_STATUSES
        ).exists()
    ):
        raise BusinessRuleError(
            _("Un inventaire annuel est déjà ouvert sur ce magasin."), code="already_open"
        )
    selection, lines = plan_lines(warehouse, mode=mode, selection=selection, limit=limit)
    if not lines:
        raise BusinessRuleError(_("Aucune ligne à compter."), code="nothing_to_count")
    count = StockCount.objects.create(
        warehouse=warehouse,
        code=next_code(warehouse.site.organisation_id, ObjectType.COUNT, site=warehouse.site),
        mode=mode,
        status=CountStatus.DRAFT,
        planned_on=planned_on,
        selection=selection,
        created_by=user,
        updated_by=user,
    )
    StockCountLine.objects.bulk_create(
        StockCountLine(
            stock_count=count, item_stock=line, lot=lot, created_by=user, updated_by=user
        )
        for line, lot in lines
    )
    return count


# Comptage, validation, annulation (tâche 2)

MONEY = Decimal("0.001")
QTY = Decimal("0.001")


def _closed() -> BusinessRuleError:
    return BusinessRuleError(_("Cet inventaire est clos."), code="closed")


def _locked_count(count: StockCount) -> StockCount:
    return StockCount.objects.select_for_update().select_related("warehouse__site").get(pk=count.pk)


def _require_counting(count: StockCount) -> None:
    if count.status not in (CountStatus.DRAFT, CountStatus.IN_PROGRESS):
        if count.status == CountStatus.COUNTED:
            raise BusinessRuleError(
                _("Le comptage est terminé ; faites recompter la ligne."), code="already_counted"
            )
        raise _closed()


@transaction.atomic
def record(line: StockCountLine, *, counted_qty=None, counted_serials=None, user) -> StockCountLine:
    """Saisie (ou nouvelle saisie) d'une ligne ; la quantité attendue est figée à cet instant.
    Article sérialisé (lot 20.1) : on compte la liste des n° présents ; la quantité comptée est
    leur nombre, les n° en stock à cet instant sont figés comme attendus."""
    count = _locked_count(line.stock_count)
    _require_counting(count)
    line = StockCountLine.objects.select_for_update().get(pk=line.pk)
    item_stock = (
        ItemStock.objects.select_for_update()
        .select_related("item", "warehouse")
        .get(pk=line.item_stock_id)
    )
    numbers = None
    if serials.is_serial(item_stock.item):
        if counted_serials is None:
            raise ValidationError(
                {"counted_serials": [_("Article suivi par n° de série : listez les n° présents.")]}
            )
        numbers = serials.normalize(counted_serials, field="counted_serials")
        counted_qty = len(numbers)
    elif counted_serials:
        raise ValidationError({"counted_serials": [_("Article non suivi par n° de série.")]})
    try:
        counted = Decimal(counted_qty).quantize(QTY, rounding=ROUND_HALF_UP)
    except (InvalidOperation, TypeError, ValueError):
        raise ValidationError({"counted_qty": [_("Quantité invalide.")]}) from None
    if counted < 0:
        raise ValidationError({"counted_qty": [_("La quantité ne peut pas être négative.")]})
    if numbers is not None:
        line.counted_serials = numbers
        line.expected_serials = sorted(
            SerialUnit.objects.filter(
                item=item_stock.item, warehouse=item_stock.warehouse, state=SerialState.IN_STOCK
            ).values_list("serial_number", flat=True)
        )
    if item_stock.item.tracking == Tracking.LOT and line.lot_id is None and counted > 0:
        raise BusinessRuleError(
            _("Article suivi par lot sans lot en stock : enregistrez une entrée avec son lot."),
            code="lot_required",
        )
    if line.lot_id is not None:
        expected = LotStock.objects.filter(lot_id=line.lot_id, item_stock=item_stock).values_list(
            "quantity", flat=True
        ).first() or Decimal(0)
    else:
        expected = item_stock.qty_on_hand
    line.expected_qty = expected
    line.counted_qty = counted
    line.variance = counted - expected
    line.variance_value = (line.variance * item_stock.average_cost).quantize(
        MONEY, rounding=ROUND_HALF_UP
    )
    line.counted_by = user
    line.counted_at = timezone.now()
    line.updated_by = user
    line.save()
    if count.status == CountStatus.DRAFT:
        count.status = CountStatus.IN_PROGRESS
        count.updated_by = user
        count.save(update_fields=["status", "updated_by", "updated_at"])
    return line


@transaction.atomic
def finish(count: StockCount, *, user) -> StockCount:
    """Fin du comptage : toutes les lignes doivent être comptées."""
    count = _locked_count(count)
    _require_counting(count)
    missing = count.lines.filter(counted_qty__isnull=True).count()
    if missing:
        raise BusinessRuleError(
            _("%(n)s ligne(s) restent à compter.") % {"n": missing}, code="incomplete"
        )
    count.status = CountStatus.COUNTED
    count.counted_at = timezone.now()
    count.updated_by = user
    count.save(update_fields=["status", "counted_at", "updated_by", "updated_at"])
    return count


@transaction.atomic
def recount(line: StockCountLine, *, user) -> StockCount:
    """Remet une ligne à compter (décision de qui valide) ; l'inventaire repasse « En cours »."""
    count = _locked_count(line.stock_count)
    if count.status not in (CountStatus.IN_PROGRESS, CountStatus.COUNTED):
        raise _closed()
    StockCountLine.objects.filter(pk=line.pk).update(
        expected_qty=None,
        counted_qty=None,
        expected_serials=None,
        counted_serials=None,
        variance=None,
        variance_value=None,
        counted_by=None,
        counted_at=None,
        updated_by=user,
        updated_at=timezone.now(),
    )
    count.status = CountStatus.IN_PROGRESS
    count.counted_at = None
    count.updated_by = user
    count.save(update_fields=["status", "counted_at", "updated_by", "updated_at"])
    return count


@transaction.atomic
def validate(count: StockCount, *, user, comment: str = "") -> StockCount:
    """Validation des écarts (responsable) : chaque écart non nul est ajusté au CUMP, tout ou
    rien ; la date du comptage devient le dernier comptage de chaque ligne de stock."""
    count = _locked_count(count)
    if count.status != CountStatus.COUNTED:
        if count.status in (CountStatus.DRAFT, CountStatus.IN_PROGRESS):
            raise BusinessRuleError(_("Le comptage n'est pas terminé."), code="not_counted")
        raise _closed()
    label = _("Inventaire %(code)s") % {"code": count.code}
    counted_on: dict = {}
    lines = count.lines.select_related("item_stock__item", "item_stock__warehouse", "lot")
    for line in lines:
        day = timezone.localdate(line.counted_at)
        counted_on[line.item_stock_id] = max(day, counted_on.get(line.item_stock_id, day))
        if line.counted_serials is not None and serials.is_serial(line.item_stock.item):
            _validate_serial_line(line, label, user)
            continue
        if not line.variance:
            continue
        movement = stock.adjust(
            line.item_stock.item,
            line.item_stock.warehouse,
            line.variance,
            user=user,
            comment=label,
            lot=line.lot,
            allow_reserved=True,
        )
        line.adjustment = movement[0] if isinstance(movement, list) else movement
        line.updated_by = user
        line.save(update_fields=["adjustment", "updated_by", "updated_at"])
    for item_stock_id, day in counted_on.items():
        ItemStock.objects.filter(pk=item_stock_id).update(last_counted_on=day)
    count.status = CountStatus.VALIDATED
    count.validated_by = user
    count.validated_at = timezone.now()
    count.comment = (comment or "").strip()
    count.updated_by = user
    count.save(
        update_fields=[
            "status",
            "validated_by",
            "validated_at",
            "comment",
            "updated_by",
            "updated_at",
        ]
    )
    return count


def _validate_serial_line(line: StockCountLine, label: str, user) -> None:
    """Écarts d'une ligne sérialisée : les n° attendus non comptés et toujours en stock ici
    passent introuvables ; les n° comptés inattendus (et pas déjà en stock ici) sont retrouvés ou
    créés. Un n° d'une unité dans un autre état bloque la validation."""
    item, warehouse = line.item_stock.item, line.item_stock.warehouse
    expected, counted = set(line.expected_serials or []), set(line.counted_serials or [])
    here = {
        unit.serial_number: unit
        for unit in SerialUnit.objects.filter(
            item=item, warehouse=warehouse, state=SerialState.IN_STOCK
        )
    }
    missing = [here[number] for number in sorted(expected - counted) if number in here]
    extra = sorted(number for number in counted - expected if number not in here)
    conflicts = (
        SerialUnit.objects.filter(item=item, serial_number__in=extra)
        .exclude(state=SerialState.MISSING)
        .order_by("serial_number")
    )
    if conflicts:
        raise BusinessRuleError(
            _("%(item)s : n° dans un autre état, régularisez-les d'abord : %(n)s.")
            % {
                "item": item.code,
                "n": ", ".join(
                    f"{unit.serial_number} ({unit.get_state_display().lower()})"
                    for unit in conflicts
                ),
            },
            code="serial_conflict",
        )
    movements = []
    if missing:
        movements.append(
            stock.adjust(
                item,
                warehouse,
                -len(missing),
                user=user,
                comment=label,
                allow_reserved=True,
                serial_units=missing,
            )
        )
    if extra:
        movements.append(
            stock.adjust(
                item, warehouse, len(extra), user=user, comment=label, serial_numbers=extra
            )
        )
    if movements:
        first = movements[0]
        line.adjustment = first[0] if isinstance(first, list) else first
        line.updated_by = user
        line.save(update_fields=["adjustment", "updated_by", "updated_at"])


@transaction.atomic
def cancel(count: StockCount, *, user) -> StockCount:
    """Annulation d'un inventaire ouvert : ses lignes redeviennent disponibles."""
    count = _locked_count(count)
    if count.status not in OPEN_STATUSES:
        raise _closed()
    count.status = CountStatus.CANCELLED
    count.updated_by = user
    count.save(update_fields=["status", "updated_by", "updated_at"])
    return count
