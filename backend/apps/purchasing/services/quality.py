"""Qualité des commandes et des fournisseurs (SPEC 11.7, lot 10.2) : calculée à la lecture.

Ponctualité : une réception est à l'heure si elle arrive au plus tard à la date de référence de la
ligne (première date promise, pour qu'un report ne masque pas un retard). Conformité : quantité
acceptée / quantité reçue. Taux `None` quand il n'y a rien à mesurer."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Prefetch
from django.utils import timezone

from apps.common.dates import business_days_between
from apps.purchasing.models import (
    OPEN_ORDER_STATES,
    NonConformity,
    NonConformityStatus,
    PriceHistory,
    PurchaseOrder,
    PurchaseOrderLine,
    PurchaseOrderStatus,
    ReceiptLine,
)

ZERO = Decimal(0)
S = PurchaseOrderStatus


def rate(numerator, denominator) -> float | None:
    if not denominator:
        return None
    return round(float(numerator) / float(denominator), 4)


def _mean(values: list) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _day(moment) -> date:
    return timezone.localdate(moment)


def announced_lead_time(line: PurchaseOrderLine) -> int | None:
    if line.supplier_item_id and line.supplier_item.lead_time_days is not None:
        return line.supplier_item.lead_time_days
    supplier = line.purchase_order.supplier
    return supplier.total_lead_time_days


def reference_date(line: PurchaseOrderLine) -> date | None:
    """Date à laquelle la ligne devait être livrée : première date promise, sinon date souhaitée
    de la ligne, sinon livraison souhaitée du BC, sinon date de commande + délai annoncé."""
    if line.initial_promised_on:
        return line.initial_promised_on
    if line.requested_on:
        return line.requested_on
    order = line.purchase_order
    if order.requested_delivery_on:
        return order.requested_delivery_on
    if order.ordered_on:
        return order.ordered_on + timedelta(days=announced_lead_time(line) or 0)
    return None


def _on_time(receipt_line: ReceiptLine) -> bool:
    reference = reference_date(receipt_line.purchase_order_line)
    return reference is None or _day(receipt_line.receipt.received_at) <= reference


# Par commande


def _line_quality(line: PurchaseOrderLine) -> dict:
    rows = list(line.receipt_lines.all())
    received = sum((row.quantity_received for row in rows), ZERO)
    accepted = sum((row.quantity_accepted for row in rows), ZERO)
    rejected = sum((row.quantity_rejected for row in rows), ZERO)
    on_time = sum((row.quantity_received for row in rows if _on_time(row)), ZERO)
    return {
        "line": line.pk,
        "label": f"{line.item.code} {line.item.name}" if line.item_id else line.description,
        "ordered": line.quantity_ordered,
        "received": received,
        "accepted": accepted,
        "rejected": rejected,
        "on_time": on_time,
        "late": received - on_time,
        "remaining": line.remaining,
    }


def _with_rates(row: dict) -> dict:
    row["conformity_rate"] = rate(row["accepted"], row["received"])
    row["on_time_rate"] = rate(row["on_time"], row["received"])
    row["fill_rate"] = rate(row["accepted"], row["ordered"])
    return row


def order_quality(order: PurchaseOrder) -> dict:
    """Commandé, reçu, conforme, non conforme, à temps, en retard, reste : par ligne et au total."""
    lines = (
        order.lines.select_related("item", "supplier_item", "purchase_order__supplier")
        .prefetch_related(
            Prefetch("receipt_lines", queryset=ReceiptLine.objects.select_related("receipt"))
        )
        .order_by("created_at")
    )
    rows = [_with_rates(_line_quality(line)) for line in lines]
    keys = ("ordered", "received", "accepted", "rejected", "on_time", "late", "remaining")
    totals = _with_rates({key: sum((row[key] for row in rows), ZERO) for key in keys})
    open_ncs = order.nonconformities.exclude(status=NonConformityStatus.CLOSED).count()
    return {"lines": rows, "totals": totals, "open_nonconformities": open_ncs}


# Par fournisseur


def receipt_lines(*, start: date, end: date, site_ids=None, **filters):
    rows = ReceiptLine.objects.filter(
        receipt__received_at__date__gte=start, receipt__received_at__date__lte=end, **filters
    ).select_related(
        "receipt",
        "purchase_order_line__supplier_item",
        "purchase_order_line__purchase_order__supplier",
    )
    if site_ids is not None:
        rows = rows.filter(receipt__purchase_order__site_id__in=site_ids)
    return rows


def receipt_metrics(rows: list[ReceiptLine]) -> dict:
    """Ponctualité, conformité, retard moyen, écart et respect du délai annoncé."""
    on_time = [row for row in rows if _on_time(row)]
    delays = []
    deviations = []
    within = []
    for row in rows:
        line = row.purchase_order_line
        reference = reference_date(line)
        received = _day(row.receipt.received_at)
        if reference is not None and received > reference:
            delays.append((received - reference).days)
        ordered_on = line.purchase_order.ordered_on
        announced = announced_lead_time(line)
        if ordered_on is not None and announced is not None:
            real = (received - ordered_on).days
            deviations.append(real - announced)
            within.append(real <= announced)
    received = sum((row.quantity_received for row in rows), ZERO)
    accepted = sum((row.quantity_accepted for row in rows), ZERO)
    return {
        "received_lines": len(rows),
        "on_time_rate": rate(len(on_time), len(rows)),
        "conformity_rate": rate(accepted, received),
        "avg_delay_days": _mean(delays),
        "lead_time_deviation_days": _mean(deviations),
        "lead_time_compliance_rate": rate(sum(within), len(within)),
    }


def _previous_price(line: PurchaseOrderLine) -> Decimal | None:
    order = line.purchase_order
    previous = (
        PriceHistory.objects.filter(
            supplier_item_id=line.supplier_item_id,
            currency=order.currency,
            effective_on__lt=order.ordered_on,
        )
        .order_by("-effective_on", "-created_at")
        .first()
    )
    return previous.unit_price if previous is not None else None


def _price_compliance(lines: list[PurchaseOrderLine]) -> float | None:
    """Prix du BC ≤ dernier prix connu de la condition avant la commande ; sans prix antérieur,
    la ligne est conforme."""
    checked = [line for line in lines if line.supplier_item_id and line.purchase_order.ordered_on]
    compliant = 0
    for line in checked:
        previous = _previous_price(line)
        if previous is None or line.unit_price <= previous:
            compliant += 1
    return rate(compliant, len(checked))


def _sent_orders(*, start: date, end: date, site_ids=None, **filters):
    orders = PurchaseOrder.objects.filter(
        sent_at__date__gte=start, sent_at__date__lte=end, deleted_at__isnull=True, **filters
    ).exclude(status=S.DRAFT)
    if site_ids is not None:
        orders = orders.filter(site_id__in=site_ids)
    return orders


def _confirmation_rate(orders, today: date) -> float | None:
    """BC confirmés sous 2 jours ouvrés après l'envoi ; un BC envoyé depuis moins de 2 jours
    ouvrés et pas encore confirmé n'est pas compté."""
    counted = confirmed = 0
    for order in orders:
        sent_on = _day(order.sent_at)
        if order.confirmed_at is not None:
            counted += 1
            if business_days_between(sent_on, _day(order.confirmed_at)) <= 2:
                confirmed += 1
        elif business_days_between(sent_on, today) > 2:
            counted += 1
    return rate(confirmed, counted)


def _month_starts(end: date, count: int = 12) -> list[date]:
    first = end.replace(day=1)
    months = []
    for _ in range(count):
        months.append(first)
        first = (first - timedelta(days=1)).replace(day=1)
    return list(reversed(months))


def _next_month(day: date) -> date:
    return (day.replace(day=28) + timedelta(days=4)).replace(day=1)


def supplier_quality(supplier, *, start: date, end: date, site_ids=None, today=None) -> dict:
    """Indicateurs de SPEC 11.7 et de l'onglet « Suivi des commandes » sur la période."""
    from apps.purchasing import selectors
    from apps.purchasing.services.orders import to_tnd

    today = today or timezone.localdate()
    rows = list(
        receipt_lines(
            start=start,
            end=end,
            site_ids=site_ids,
            receipt__purchase_order__supplier=supplier,
        )
    )
    result = receipt_metrics(rows)
    sent = list(_sent_orders(start=start, end=end, site_ids=site_ids, supplier=supplier))
    lines = list(
        PurchaseOrderLine.objects.filter(purchase_order__in=sent).select_related(
            "purchase_order", "supplier_item"
        )
    )
    result["price_compliance_rate"] = _price_compliance(lines)
    result["confirmation_rate"] = _confirmation_rate(sent, today)
    result["avg_reschedules"] = _mean([line.reschedule_count for line in lines])
    open_orders = PurchaseOrder.objects.filter(
        supplier=supplier, status__in=OPEN_ORDER_STATES, deleted_at__isnull=True
    ).select_related("organisation")
    if site_ids is not None:
        open_orders = open_orders.filter(site_id__in=site_ids)
    open_orders = list(open_orders)
    amount = ZERO
    for order in open_orders:
        remaining = sum((line.remaining * line.unit_price for line in order.lines.all()), ZERO)
        amount += to_tnd(order, remaining) or ZERO
    result["open_orders"] = {"count": len(open_orders), "amount": amount.quantize(Decimal("0.001"))}
    tracked = selectors.tracked_lines(
        PurchaseOrderLine.objects.filter(purchase_order__in=open_orders), today=today
    )
    result["late_lines"] = sum(1 for line in tracked if line.late_days > 0)
    result["at_risk_lines"] = sum(1 for line in tracked if line.is_at_risk)
    ncs = NonConformity.objects.filter(supplier=supplier).exclude(status=NonConformityStatus.CLOSED)
    if site_ids is not None:
        ncs = ncs.filter(site_id__in=site_ids)
    result["open_nonconformities"] = ncs.count()
    months = _month_starts(end)
    history = list(
        receipt_lines(
            start=months[0],
            end=end,
            site_ids=site_ids,
            receipt__purchase_order__supplier=supplier,
        )
    )
    monthly = []
    for month in months:
        in_month = [
            row for row in history if month <= _day(row.receipt.received_at) < _next_month(month)
        ]
        metrics = receipt_metrics(in_month)
        monthly.append(
            {
                "month": month.strftime("%Y-%m"),
                "received_lines": metrics["received_lines"],
                "on_time_rate": metrics["on_time_rate"],
                "conformity_rate": metrics["conformity_rate"],
            }
        )
    result["monthly"] = monthly
    return result


def supplier_rates(organisation, *, start: date, end: date) -> dict:
    """Ponctualité, conformité, respect des prix et du délai annoncé de chaque fournisseur de
    l'organisation sur la période, en une passe (classements)."""
    by_supplier: dict = defaultdict(list)
    for row in receipt_lines(
        start=start, end=end, receipt__purchase_order__organisation=organisation
    ):
        by_supplier[row.purchase_order_line.purchase_order.supplier_id].append(row)
    lines_by_supplier: dict = defaultdict(list)
    for line in PurchaseOrderLine.objects.filter(
        purchase_order__in=_sent_orders(start=start, end=end, organisation=organisation)
    ).select_related("purchase_order", "supplier_item"):
        lines_by_supplier[line.purchase_order.supplier_id].append(line)
    open_ncs: dict = defaultdict(int)
    for supplier_id in (
        NonConformity.objects.filter(organisation=organisation)
        .exclude(status=NonConformityStatus.CLOSED)
        .values_list("supplier_id", flat=True)
    ):
        open_ncs[supplier_id] += 1
    result = {}
    for supplier_id in set(by_supplier) | set(lines_by_supplier):
        metrics = receipt_metrics(by_supplier.get(supplier_id, []))
        metrics["price_compliance_rate"] = _price_compliance(lines_by_supplier.get(supplier_id, []))
        metrics["open_nonconformities"] = open_ncs.get(supplier_id, 0)
        result[supplier_id] = metrics
    return result


# Par article


def item_purchase_history(item, *, site_ids, start=None, end=None, supplier=None) -> dict:
    """Lignes de BC de l'article (envoyés et suivants), plus récentes d'abord, en TND ; synthèse
    par fournisseur."""
    from apps.purchasing.services.orders import unit_cost_tnd

    today = timezone.localdate()
    lines = (
        PurchaseOrderLine.objects.filter(item=item, purchase_order__deleted_at__isnull=True)
        .exclude(purchase_order__status__in=[S.DRAFT, S.CANCELLED])
        .select_related(
            "supplier_item",
            "purchase_order__supplier",
            "purchase_order__site",
            "purchase_order__organisation",
        )
        .prefetch_related(
            Prefetch("receipt_lines", queryset=ReceiptLine.objects.select_related("receipt"))
        )
        .order_by("-purchase_order__ordered_on", "-created_at")
    )
    if site_ids is not None:
        lines = lines.filter(purchase_order__site_id__in=site_ids)
    if start is not None:
        lines = lines.filter(purchase_order__ordered_on__gte=start)
    if end is not None:
        lines = lines.filter(purchase_order__ordered_on__lte=end)
    if supplier is not None:
        lines = lines.filter(purchase_order__supplier=supplier)
    rows = []
    for line in lines:
        order = line.purchase_order
        receipts = list(line.receipt_lines.all())
        received = sum((row.quantity_received for row in receipts), ZERO)
        rejected = sum((row.quantity_rejected for row in receipts), ZERO)
        reference = reference_date(line)
        last = max((_day(row.receipt.received_at) for row in receipts), default=None)
        if not receipts:
            on_time = None
            pending = order.status in OPEN_ORDER_STATES and reference is not None
            delay = max((today - reference).days, 0) if pending else 0
        else:
            on_time = all(_on_time(row) for row in receipts)
            delay = max((last - reference).days, 0) if reference is not None else 0
        cost = unit_cost_tnd(order, line.unit_price)
        rows.append(
            {
                "order_id": order.pk,
                "order_code": order.code,
                "order_status": order.status,
                "site_code": order.site.code,
                "supplier": order.supplier_id,
                "supplier_name": order.supplier.name,
                "ordered_on": order.ordered_on,
                "quantity_ordered": line.quantity_ordered,
                "quantity_received": received,
                "quantity_accepted": line.quantity_received,
                "quantity_rejected": rejected,
                "unit_price": line.unit_price,
                "currency": order.currency,
                "unit_cost_tnd": cost,
                "amount_tnd": None
                if cost is None
                else (line.quantity_ordered * cost).quantize(Decimal("0.001")),
                "reference_date": reference,
                "last_receipt_on": last,
                "on_time": on_time,
                "delay_days": delay,
                "tracking_status": line.tracking_status,
            }
        )
    return {"lines": rows, "by_supplier": _by_supplier(rows)}


def _by_supplier(rows: list[dict]) -> list[dict]:
    groups: dict = defaultdict(list)
    for row in rows:
        groups[row["supplier"]].append(row)
    summary = []
    for supplier_id, items in groups.items():
        priced = [row for row in items if row["unit_cost_tnd"] is not None]
        weight = sum((row["quantity_ordered"] for row in priced), ZERO)
        average = (
            (
                sum((row["quantity_ordered"] * row["unit_cost_tnd"] for row in priced), ZERO)
                / weight
            ).quantize(Decimal("0.001"))
            if weight
            else None
        )
        measured = [row for row in items if row["on_time"] is not None]
        summary.append(
            {
                "supplier": supplier_id,
                "supplier_name": items[0]["supplier_name"],
                "orders": len({row["order_id"] for row in items}),
                "quantity_ordered": sum((row["quantity_ordered"] for row in items), ZERO),
                "quantity_accepted": sum((row["quantity_accepted"] for row in items), ZERO),
                "quantity_rejected": sum((row["quantity_rejected"] for row in items), ZERO),
                "on_time_rate": rate(sum(1 for row in measured if row["on_time"]), len(measured)),
                "conformity_rate": rate(
                    sum((row["quantity_accepted"] for row in items), ZERO),
                    sum((row["quantity_received"] for row in items), ZERO),
                ),
                "avg_cost_tnd": average,
                "last_cost_tnd": priced[0]["unit_cost_tnd"] if priced else None,
                "last_ordered_on": items[0]["ordered_on"],
            }
        )
    summary.sort(key=lambda row: row["last_ordered_on"] or date.min, reverse=True)
    return summary
