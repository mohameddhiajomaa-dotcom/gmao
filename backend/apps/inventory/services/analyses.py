"""Analyses de stock (lot 25.1, SPEC 10.7, 02 § 18, E80).

- Valeur du stock à un instant : dernier mouvement de chaque ligne (quantité après × CUMP après).
- Rotation (12 mois) : sorties nettes (sorties − retours) ÷ valeur moyenne, moyenne des valeurs
  à maintenant et aux 12 derniers débuts de mois.
- Taux de service (en lignes) : demandées = servies immédiatement + ruptures ; une sortie pour OT
  est servie immédiatement s'il n'y a pas de rupture antérieure ou simultanée sur le même article,
  magasin et OT (une sortie qui solde une rupture ne compte pas).
- ABC × criticité : classe d'importance du lot 11.1 (pas de seconde ABC) × criticité de l'article.
- Stock dormant : en stock, aucune sortie depuis N mois. Pièces à revoir : règle 12."""

from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal

from django.db.models import (
    DecimalField,
    Exists,
    F,
    Max,
    OuterRef,
    Q,
    Subquery,
    Sum,
)
from django.utils import timezone

from apps.core.models import Site
from apps.inventory.models import (
    Item,
    ItemCriticality,
    ItemStock,
    MovementType,
    StockMovement,
    StockoutEvent,
)
from apps.inventory.services.replenishment import settings_for

MONEY = Decimal("0.001")
RATE = Decimal("0.001")
MONTH_DAYS = 30


def _money(value) -> Decimal:
    return Decimal(value or 0).quantize(MONEY)


def _ratio(part, whole) -> Decimal | None:
    return (Decimal(part) / Decimal(whole)).quantize(RATE) if whole else None


def _lines(site_ids):
    return ItemStock.objects.filter(warehouse__site_id__in=site_ids)


def stock_value(site_ids) -> Decimal:
    total = (
        _lines(site_ids)
        .filter(qty_on_hand__gt=0)
        .aggregate(value=Sum(F("qty_on_hand") * F("average_cost"), output_field=DecimalField()))[
            "value"
        ]
    )
    return _money(total)


def value_at(site_ids, moment: datetime) -> Decimal:
    last = StockMovement.objects.filter(
        item_stock=OuterRef("pk"), performed_at__lte=moment
    ).order_by("-performed_at", "-created_at")
    rows = (
        _lines(site_ids)
        .annotate(
            qty=Subquery(last.values("qty_after")[:1]),
            cost=Subquery(last.values("average_cost_after")[:1]),
        )
        .filter(qty__isnull=False)
    )
    total = rows.aggregate(
        value=Sum(F("qty") * F("cost"), output_field=DecimalField(max_digits=20, decimal_places=6))
    )["value"]
    return _money(total)


def _month_starts(now: datetime, count: int = 12) -> list[datetime]:
    local = timezone.localtime(now)
    first = local.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    starts = []
    for _index in range(count):
        starts.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    return starts


def rotation(site_ids, *, now: datetime | None = None) -> dict:
    now = now or timezone.now()
    start = now - timedelta(days=365)
    movements = StockMovement.objects.filter(
        item_stock__warehouse__site_id__in=site_ids, performed_at__gte=start, performed_at__lte=now
    )
    issued = movements.filter(movement_type=MovementType.ISSUE).aggregate(v=Sum("total_cost"))["v"]
    returned = movements.filter(movement_type=MovementType.RETURN).aggregate(v=Sum("total_cost"))[
        "v"
    ]
    issued_value = _money(abs(issued or 0) - abs(returned or 0))
    points = [now, *_month_starts(now)]
    average = _money(sum((value_at(site_ids, point) for point in points), Decimal(0)) / len(points))
    return {
        "issued_value": issued_value,
        "average_value": average,
        "rate": (issued_value / average).quantize(Decimal("0.01")) if average else None,
    }


def _issues(site_ids, start, end):
    return StockMovement.objects.filter(
        item_stock__warehouse__site_id__in=site_ids,
        movement_type=MovementType.ISSUE,
        work_order__isnull=False,
        performed_at__gte=start,
        performed_at__lte=end,
    )


def _stockout_events(site_ids, start, end):
    return StockoutEvent.objects.filter(
        item_stock__warehouse__site_id__in=site_ids, occurred_at__gte=start, occurred_at__lte=end
    )


def service_rate(site_ids, *, start: datetime, end: datetime) -> dict:
    earlier = StockoutEvent.objects.filter(
        item_stock=OuterRef("item_stock"),
        work_order=OuterRef("work_order"),
        occurred_at__lte=OuterRef("performed_at"),
    )
    served = (
        _issues(site_ids, start, end)
        .annotate(blocked=Exists(earlier))
        .filter(blocked=False)
        .values("item_stock__item__criticality")
    )
    served_by: dict = defaultdict(int)
    for row in served:
        served_by[row["item_stock__item__criticality"]] += 1
    stockouts_by: dict = defaultdict(int)
    for row in _stockout_events(site_ids, start, end).values("item_stock__item__criticality"):
        stockouts_by[row["item_stock__item__criticality"]] += 1
    site = Site.objects.filter(pk__in=site_ids).select_related("organisation").first()
    targets = settings_for(site.organisation if site else None)["service_levels"]
    by_criticality = []
    for criticality in ItemCriticality.values:
        done, missed = served_by[criticality], stockouts_by[criticality]
        by_criticality.append(
            {
                "criticality": criticality,
                "served": done,
                "stockouts": missed,
                "rate": _ratio(done, done + missed),
                "target": Decimal(str(targets[criticality])).quantize(RATE),
            }
        )
    total_served = sum(served_by.values())
    total_missed = sum(stockouts_by.values())
    return {
        "served": total_served,
        "stockouts": total_missed,
        "requested": total_served + total_missed,
        "rate": _ratio(total_served, total_served + total_missed),
        "by_criticality": by_criticality,
    }


def stockouts(site_ids, *, start: datetime, end: datetime) -> list[dict]:
    later = StockMovement.objects.filter(
        item_stock=OuterRef("item_stock"),
        work_order=OuterRef("work_order"),
        movement_type=MovementType.ISSUE,
        performed_at__gt=OuterRef("occurred_at"),
    )
    rows = (
        _stockout_events(site_ids, start, end)
        .annotate(served_later=Exists(later))
        .select_related("item_stock__item", "item_stock__warehouse", "work_order")
        .order_by("-occurred_at")
    )
    return [
        {
            "item": row.item_stock.item_id,
            "item_code": row.item_stock.item.code,
            "item_name": row.item_stock.item.name,
            "criticality": row.item_stock.item.criticality,
            "warehouse_code": row.item_stock.warehouse.code,
            "work_order": row.work_order_id,
            "work_order_code": row.work_order.code if row.work_order_id else "",
            "requested_qty": row.requested_qty,
            "available_qty": row.available_qty,
            "occurred_at": row.occurred_at,
            "served_later": bool(row.served_later or row.resolved_at),
        }
        for row in rows
    ]


def _by_item(lines) -> dict:
    items: dict = {}
    for line in lines.select_related("item"):
        row = items.setdefault(
            line.item_id,
            {"item": line.item, "qty": Decimal(0), "value": Decimal(0)},
        )
        row["qty"] += line.qty_on_hand
        row["value"] += line.qty_on_hand * line.average_cost
    return items


def abc_criticality(site_ids) -> list[dict]:
    """Cases (classe d'importance du lot 11.1 ou « - » si non classé) × criticité."""
    held = _by_item(_lines(site_ids).filter(qty_on_hand__gt=0))
    classes = dict(
        Item.objects.filter(pk__in=list(held), classification__isnull=False).values_list(
            "pk", "classification__importance"
        )
    )
    cells: dict = {}
    for item_id, row in held.items():
        key = (classes.get(item_id) or "-", row["item"].criticality)
        cell = cells.setdefault(key, {"items": 0, "value": Decimal(0)})
        cell["items"] += 1
        cell["value"] += row["value"]
    return [
        {
            "importance": key[0],
            "criticality": key[1],
            "items": cell["items"],
            "value": _money(cell["value"]),
        }
        for key, cell in sorted(cells.items())
    ]


def dormant(site_ids, *, months: int = 12, now: datetime | None = None) -> list[dict]:
    now = now or timezone.now()
    limit = now - timedelta(days=months * MONTH_DAYS)
    lines = _lines(site_ids).filter(qty_on_hand__gt=0)
    last_issue = dict(
        StockMovement.objects.filter(item_stock__in=lines, movement_type=MovementType.ISSUE)
        .values("item_stock__item")
        .annotate(last=Max("performed_at"))
        .values_list("item_stock__item", "last")
    )
    rows = []
    for item_id, row in _by_item(lines).items():
        last = last_issue.get(item_id)
        if last is None or last < limit:
            rows.append(
                {
                    "item": item_id,
                    "item_code": row["item"].code,
                    "item_name": row["item"].name,
                    "criticality": row["item"].criticality,
                    "qty": row["qty"],
                    "value": _money(row["value"]),
                    "last_issue_at": last,
                }
            )
    return sorted(rows, key=lambda row: (-row["value"], row["item_code"]))


def obsolete(site_ids) -> list[dict]:
    items = (
        Item.objects.filter(review_status="TO_REVIEW")
        .filter(Q(stock_lines__warehouse__site_id__in=site_ids) | Q(stock_lines__isnull=True))
        .distinct()
    )
    held = _by_item(_lines(site_ids).filter(item__in=items))
    rows = [
        {
            "item": item.pk,
            "item_code": item.code,
            "item_name": item.name,
            "reason": item.review_reason,
            "qty": held.get(item.pk, {}).get("qty", Decimal(0)),
            "value": _money(held.get(item.pk, {}).get("value", 0)),
        }
        for item in items
    ]
    return sorted(rows, key=lambda row: (-row["value"], row["item_code"]))


def analyses(site_ids, *, months: int = 12) -> dict:
    now = timezone.now()
    start = now - timedelta(days=365)
    return {
        "value": stock_value(site_ids),
        "rotation": rotation(site_ids, now=now),
        "service": service_rate(site_ids, start=start, end=now),
        "stockouts": stockouts(site_ids, start=start, end=now)[:50],
        "abc": abc_criticality(site_ids),
        "dormant": dormant(site_ids, months=months, now=now),
        "obsolete": obsolete(site_ids),
    }
