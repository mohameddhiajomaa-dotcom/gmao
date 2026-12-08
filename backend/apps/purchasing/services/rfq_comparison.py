"""Tableau comparatif des offres d'une demande de prix (SPEC 11.5, lot 21, E76, choix 10).

Lignes × fournisseurs consultés : prix en devise et en TND, montant, délai, équivalent proposé,
meilleur prix de la ligne, écart à l'estimation de la DA ; par fournisseur : conditions, total
(« partiel » si des lignes ne sont pas cotées), note et rang du classement global (lot 10.2).
Sans taux de change, rien n'est converti : la colonne reste hors du meilleur prix et du meilleur
total."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from apps.purchasing.models import Quote, Rfq

PRICE_Q = Decimal("0.0001")
MONEY_Q = Decimal("0.001")


def _rate(quote: Quote, organisation) -> Decimal | None:
    if quote.currency == organisation.currency:
        return Decimal(1)
    return quote.exchange_rate or None


def _convert(amount, rate, step: Decimal) -> Decimal | None:
    if rate is None or amount is None:
        return None
    return (Decimal(amount) * rate).quantize(step, rounding=ROUND_HALF_UP)


def _estimate(line) -> Decimal | None:
    """Prix estimé en TND : moyenne pondérée des lignes de DA, sinon coût de référence."""
    rows = [row for row in line.request_lines.all() if row.estimated_unit_price is not None]
    quantity = sum((row.quantity for row in rows), Decimal(0))
    if rows and quantity:
        total = sum((row.quantity * row.estimated_unit_price for row in rows), Decimal(0))
        return (total / quantity).quantize(PRICE_Q, rounding=ROUND_HALF_UP)
    if line.item_id and line.item.reference_cost is not None:
        return Decimal(line.item.reference_cost).quantize(PRICE_Q, rounding=ROUND_HALF_UP)
    return None


def _quote_header(quote: Quote, rate, today) -> dict:
    return {
        "id": quote.pk,
        "reference": quote.reference,
        "received_on": quote.received_on,
        "valid_until": quote.valid_until,
        "expired": bool(quote.valid_until and quote.valid_until < today),
        "currency": quote.currency,
        "exchange_rate": rate,
        "incoterm": quote.incoterm,
        "payment_terms": quote.payment_terms,
        "shipping_fee": quote.shipping_fee,
        "shipping_fee_tnd": _convert(quote.shipping_fee, rate, MONEY_Q),
        "lead_time_days": quote.lead_time_days,
        "status": quote.status,
        "notes": quote.notes,
    }


def compare(rfq: Rfq, *, today=None) -> dict:
    from apps.purchasing.services import ranking

    today = today or timezone.localdate()
    organisation = rfq.organisation
    invited = list(rfq.suppliers.select_related("supplier").order_by("created_at"))
    quotes = {
        quote.rfq_supplier_id: quote
        for quote in Quote.objects.filter(rfq=rfq).prefetch_related("lines__offered_item")
    }
    quoted = {
        quote.pk: {line.rfq_line_id: line for line in quote.lines.all()}
        for quote in quotes.values()
    }
    lines = list(
        rfq.lines.select_related("item", "unit")
        .prefetch_related("request_lines__purchase_request")
        .order_by("position", "created_at")
    )
    ranks = {
        row["supplier"]: row
        for row in ranking.rank_suppliers(
            organisation, start=today - timedelta(days=ranking.WINDOW_DAYS), end=today
        )
    }

    columns = []
    rates = []
    for row in invited:
        quote = quotes.get(row.pk)
        rate = _rate(quote, organisation) if quote is not None else None
        rates.append(rate)
        cells = quoted.get(quote.pk, {}) if quote is not None else {}
        total = None
        if quote is not None:
            total = sum(
                (line.quantity * cells[line.pk].unit_price for line in lines if line.pk in cells),
                Decimal(0),
            ) + (quote.shipping_fee or 0)
            total = total.quantize(MONEY_Q, rounding=ROUND_HALF_UP)
        ranked = ranks.get(row.supplier_id)
        columns.append(
            {
                "rfq_supplier": row.pk,
                "supplier": row.supplier_id,
                "supplier_name": row.supplier.name,
                "supplier_status": row.supplier.status,
                "invitation_status": row.status,
                "sent_at": row.sent_at,
                "reminder_count": row.reminder_count,
                "decline_reason": row.decline_reason,
                "quote": _quote_header(quote, rate, today) if quote is not None else None,
                "quoted_lines": len(cells),
                "complete": quote is not None and len(cells) == len(lines),
                "total": total,
                "total_tnd": _convert(total, rate, MONEY_Q),
                "rank": ranked["rank"] if ranked else None,
                "score": round(ranked["total"] * 100) if ranked else None,
                "no_history": ranked is None,
                "best_total": False,
            }
        )
    complete = [
        col["total_tnd"] for col in columns if col["complete"] and col["total_tnd"] is not None
    ]
    if complete:
        best = min(complete)
        for column in columns:
            column["best_total"] = column["complete"] and column["total_tnd"] == best

    rows = []
    for line in lines:
        estimate = _estimate(line)
        cells = []
        awarded_quote = None
        for row, rate in zip(invited, rates, strict=True):
            quote = quotes.get(row.pk)
            quote_line = quoted.get(quote.pk, {}).get(line.pk) if quote is not None else None
            if quote_line is None:
                cells.append(None)
                continue
            unit_tnd = _convert(quote_line.unit_price, rate, PRICE_Q)
            if quote_line.awarded:
                awarded_quote = quote.pk
            gap = None
            if estimate and unit_tnd is not None:
                gap = ((unit_tnd - estimate) / estimate * 100).quantize(
                    Decimal("0.1"), rounding=ROUND_HALF_UP
                )
            offered = quote_line.offered_item
            cells.append(
                {
                    "quote": quote.pk,
                    "quote_line": quote_line.pk,
                    "unit_price": quote_line.unit_price,
                    "unit_price_tnd": unit_tnd,
                    "amount_tnd": _convert(line.quantity * quote_line.unit_price, rate, MONEY_Q),
                    "lead_time_days": quote_line.lead_time_days
                    if quote_line.lead_time_days is not None
                    else quote.lead_time_days,
                    "quantity": quote_line.quantity,
                    "offered_item": offered.pk if offered is not None else None,
                    "offered_item_code": offered.code if offered is not None else None,
                    "offered_item_name": offered.name if offered is not None else None,
                    "comment": quote_line.comment,
                    "awarded": quote_line.awarded,
                    "gap_percent": gap,
                    "best_price": False,
                }
            )
        known = [
            cell["unit_price_tnd"]
            for cell in cells
            if cell is not None and cell["unit_price_tnd"] is not None
        ]
        if known:
            best = min(known)
            for cell in cells:
                if cell is not None and cell["unit_price_tnd"] is not None:
                    cell["best_price"] = cell["unit_price_tnd"] == best
        rows.append(
            {
                "rfq_line": line.pk,
                "position": line.position,
                "item": line.item_id,
                "item_code": line.item.code if line.item_id else None,
                "item_name": line.item.name if line.item_id else None,
                "description": line.description,
                "quantity": line.quantity,
                "unit_code": line.unit.code if line.unit_id else None,
                "needed_by": line.needed_by,
                "estimated_unit_price": estimate,
                "request_codes": sorted(
                    {row.purchase_request.code for row in line.request_lines.all()}
                ),
                "awarded_quote": awarded_quote,
                "cells": cells,
            }
        )
    return {"rfq": rfq.pk, "currency": organisation.currency, "suppliers": columns, "lines": rows}
