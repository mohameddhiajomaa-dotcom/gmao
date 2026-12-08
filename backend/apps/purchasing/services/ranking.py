"""Classement multicritère des fournisseurs (lot 10.2) : poids AHP, puis somme pondérée.

Par article : prix (TND) et délai (réel sur 12 mois, sinon annoncé) de l'article, ponctualité et
conformité du fournisseur (12 mois, toutes références). Notes : prix et délai `min / x`,
ponctualité et conformité `x / max` ; une valeur inconnue prend la moyenne des notes connues du
critère (1 si aucune). Global (SPEC 11.7) : les quatre critères sont des taux (respect des prix,
respect du délai annoncé, ponctualité, conformité)."""

from collections import defaultdict
from datetime import date, timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import CompanyStatus
from apps.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderStatus,
    ReceiptLine,
    SupplierItem,
)
from apps.purchasing.services import ahp, quality
from apps.purchasing.services.conditions import save_supplier_item

WINDOW_DAYS = 365
LOWER_IS_BETTER = ("PRICE", "LEAD_TIME")
VALUE_KEYS = {
    "PRICE": "price_tnd",
    "LEAD_TIME": "lead_time_days",
    "ON_TIME": "on_time_rate",
    "CONFORMITY": "conformity_rate",
}


def exchange_rate(organisation, currency: str) -> Decimal | None:
    """1 pour la devise de l'organisation ; sinon le taux du dernier BC envoyé dans la devise."""
    if currency == organisation.currency:
        return Decimal(1)
    order = (
        PurchaseOrder.objects.filter(
            organisation=organisation,
            currency=currency,
            exchange_rate__isnull=False,
            sent_at__isnull=False,
            deleted_at__isnull=True,
        )
        .exclude(status=PurchaseOrderStatus.DRAFT)
        .order_by("-sent_at")
        .first()
    )
    return order.exchange_rate if order is not None else None


def _score(value, known: list, lower_is_better: bool) -> float:
    if lower_is_better:
        best = min(known)
        return 1.0 if value == 0 else float(best) / float(value)
    best = max(known)
    return float(value) / float(best) if best else 0.0


def _weigh(rows: list[dict], weights: dict, keys=None, normalize: bool = True) -> None:
    """Notes par critère (valeurs inconnues : moyenne des notes connues) et total pondéré."""
    keys = keys or VALUE_KEYS
    for criterion in ahp.CRITERIA:
        key = keys[criterion]
        known = [row[key] for row in rows if row[key] is not None]
        scores = []
        for row in rows:
            value = row[key]
            if value is None:
                scores.append(None)
            elif normalize:
                scores.append(_score(value, known, criterion in LOWER_IS_BETTER))
            else:
                scores.append(float(value))
        measured = [score for score in scores if score is not None]
        fallback = sum(measured) / len(measured) if measured else 1.0
        for row, score in zip(rows, scores, strict=True):
            if score is None:
                row["estimated"].append(criterion)
                score = fallback
            row["scores"][criterion] = round(score, 6)
    for row in rows:
        row["total"] = round(
            sum(weights.get(criterion, 0) * row["scores"][criterion] for criterion in ahp.CRITERIA),
            6,
        )


def _real_lead_times_of(items, since: date) -> dict:
    """{article : {fournisseur : délai réel moyen}} en une requête (audit, défaut 74)."""
    first_receipts: dict = {}
    for row in ReceiptLine.objects.filter(
        purchase_order_line__item__in=items, receipt__received_at__date__gte=since
    ).select_related("receipt", "purchase_order_line__purchase_order"):
        line = row.purchase_order_line
        received = timezone.localdate(row.receipt.received_at)
        current = first_receipts.get(line.pk)
        if current is None or received < current[2]:
            first_receipts[line.pk] = (line.item_id, line.purchase_order, received)
    leads: dict = defaultdict(lambda: defaultdict(list))
    for item_id, order, received in first_receipts.values():
        if order.ordered_on is not None:
            leads[item_id][order.supplier_id].append((received - order.ordered_on).days)
    return {
        item_id: {supplier: round(sum(days) / len(days), 1) for supplier, days in rows.items()}
        for item_id, rows in leads.items()
    }


def _real_lead_times(item, since: date) -> dict:
    """Délai réel moyen (première réception − commande) de l'article chez chaque fournisseur."""
    return _real_lead_times_of([item], since).get(item.pk, {})


def _conditions_of(items) -> dict:
    rows: dict = defaultdict(list)
    for condition in (
        SupplierItem.objects.filter(item__in=items, is_active=True)
        .exclude(supplier__status=CompanyStatus.BLOCKED)
        .select_related("supplier")
        .order_by("preference_rank", "created_at")
    ):
        rows[condition.item_id].append(condition)
    return rows


def _context(organisation, today: date | None, rates: dict | None, weights: dict | None):
    today = today or timezone.localdate()
    since = today - timedelta(days=WINDOW_DAYS)
    scoring = ahp.current(organisation)
    if rates is None:
        rates = quality.supplier_rates(organisation, start=since, end=today)
    return today, since, scoring, rates, weights or scoring.weights, {}


def rank_item(
    item, *, today=None, rates=None, weights=None, context=None, leads=None, candidates=None
) -> dict:
    """Classement des fournisseurs de l'article (conditions actives, fournisseurs non bloqués).
    `leads` et `candidates` : préchargés par `rank_items` ; le taux de change est gardé dans le
    contexte d'un article à l'autre."""
    organisation = item.organisation
    today, since, scoring, rates, weights, currencies = context or _context(
        organisation, today, rates, weights
    )
    if leads is None:
        leads = _real_lead_times(item, since)
    rows = []
    if candidates is None:
        candidates = _conditions_of([item]).get(item.pk, [])
    for condition in candidates:
        if condition.currency not in currencies:
            currencies[condition.currency] = exchange_rate(organisation, condition.currency)
        rate = currencies[condition.currency]
        supplier_rates = rates.get(condition.supplier_id) or {}
        real = leads.get(condition.supplier_id)
        rows.append(
            {
                "supplier_item": condition.pk,
                "supplier": condition.supplier_id,
                "supplier_name": condition.supplier.name,
                "is_main": condition.preference_rank == 1,
                "preference_rank": condition.preference_rank,
                "unit_price": condition.unit_price,
                "currency": condition.currency,
                "price_tnd": None
                if rate is None
                else (condition.unit_price * rate).quantize(Decimal("0.001")),
                "lead_time_days": real if real is not None else condition.lead_time_days,
                "lead_time_source": "REAL" if real is not None else "ANNOUNCED",
                "on_time_rate": supplier_rates.get("on_time_rate"),
                "conformity_rate": supplier_rates.get("conformity_rate"),
                "no_history": not supplier_rates.get("received_lines"),
                "scores": {},
                "estimated": [],
            }
        )
    _weigh(rows, weights)
    rows.sort(
        key=lambda row: (
            -row["total"],
            row["price_tnd"] is None,
            row["price_tnd"] or Decimal(0),
            row["preference_rank"],
        )
    )
    for index, row in enumerate(rows, start=1):
        row["rank"] = index
    return {
        "weights": weights,
        "consistency_ratio": float(scoring.consistency_ratio),
        "rows": rows,
    }


def rank_items(organisation, items, *, today=None) -> list[dict]:
    """Synthèse des articles qui ont au moins deux fournisseurs classés (taux calculés une fois)."""
    context = _context(organisation, today, None, None)
    items = list(items)
    for item in items:
        item.organisation = organisation  # pas de requête par article pour l'organisation
    all_leads = _real_lead_times_of(items, context[1])
    all_conditions = _conditions_of(items)
    summary = []
    for item in items:
        rows = rank_item(
            item,
            context=context,
            leads=all_leads.get(item.pk, {}),
            candidates=all_conditions.get(item.pk, []),
        )["rows"]
        if len(rows) < 2:
            continue
        best = rows[0]
        main = next((row for row in rows if row["is_main"]), None)
        summary.append(
            {
                "item": item.pk,
                "item_code": item.code,
                "item_name": item.name,
                "candidates": len(rows),
                "main_supplier_name": main["supplier_name"] if main else None,
                "main_total": main["total"] if main else None,
                "best_supplier_item": best["supplier_item"],
                "best_supplier_name": best["supplier_name"],
                "best_total": best["total"],
                "main_is_best": main is not None and main["supplier_item"] == best["supplier_item"],
            }
        )
    return summary


GLOBAL_KEYS = {
    "PRICE": "price_compliance_rate",
    "LEAD_TIME": "lead_time_compliance_rate",
    "ON_TIME": "on_time_rate",
    "CONFORMITY": "conformity_rate",
}


def rank_suppliers(organisation, *, start: date, end: date) -> list[dict]:
    """Classement global (SPEC 11.7) des fournisseurs qui ont au moins une réception."""
    from apps.core.models import Company

    scoring = ahp.current(organisation)
    rates = quality.supplier_rates(organisation, start=start, end=end)
    names = dict(Company.objects.filter(pk__in=list(rates)).values_list("pk", "name"))
    rows = []
    for supplier_id, metrics in rates.items():
        if not metrics.get("received_lines"):
            continue
        row = {
            "supplier": supplier_id,
            "supplier_name": names.get(supplier_id, ""),
            "received_lines": metrics["received_lines"],
            "avg_delay_days": metrics.get("avg_delay_days"),
            "lead_time_deviation_days": metrics.get("lead_time_deviation_days"),
            "open_nonconformities": metrics.get("open_nonconformities", 0),
            "scores": {},
            "estimated": [],
        }
        for key in GLOBAL_KEYS.values():
            row[key] = metrics.get(key)
        rows.append(row)
    _weigh(rows, scoring.weights, keys=GLOBAL_KEYS, normalize=False)
    rows.sort(key=lambda row: (-row["total"], row["supplier_name"]))
    for index, row in enumerate(rows, start=1):
        row["rank"] = index
    return rows


@transaction.atomic
def make_main(row: SupplierItem, *, user) -> SupplierItem:
    """Fait d'une condition le fournisseur principal (l'ancien principal passe au rang 2)."""
    row = SupplierItem.objects.select_related("supplier", "item").get(pk=row.pk)
    if row.supplier.status == CompanyStatus.BLOCKED:
        raise BusinessRuleError(
            _("Fournisseur bloqué : il ne peut pas être principal."), code="blocked"
        )
    if not row.is_active:
        raise BusinessRuleError(_("Cette condition d'achat est inactive."), code="inactive")
    row.preference_rank = 1
    return save_supplier_item(row, user=user)
