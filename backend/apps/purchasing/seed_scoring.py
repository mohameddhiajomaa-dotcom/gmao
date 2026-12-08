"""Pondération de démonstration des critères de classement des fournisseurs (lot 10.2).

Conformité d'abord, puis prix et ponctualité, délai en dernier (ratio de cohérence ≈ 0,004). Un
nouveau fournisseur à évaluer (sans livraison sur 12 mois) propose quelques pièces un peu moins
cher que le fournisseur principal : il apparaît « Sans historique » dans les classements."""

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.core.models import Company, CompanyStatus, Organisation, User
from apps.core.services.notifications import suppressed
from apps.inventory.models import Item
from apps.purchasing.models import Receipt, SupplierItem, SupplierScoring
from apps.purchasing.services import ahp, ranking
from apps.purchasing.services.conditions import save_supplier_item

DEMO_COMPARISONS = {
    "PRICE:LEAD_TIME": 2,
    "PRICE:ON_TIME": 1,
    "PRICE:CONFORMITY": 1 / 2,
    "LEAD_TIME:ON_TIME": 1 / 2,
    "LEAD_TIME:CONFORMITY": 1 / 3,
    "ON_TIME:CONFORMITY": 1 / 2,
}
NEW_SUPPLIER = "Électro-Maintenance du Sahel"
NEW_OFFERS = 4
DISCOUNT = Decimal("0.93")
OFFER_TYPES = {"DISTRIBUTOR", "COMPONENT_MANUFACTURER", "REPAIRER", "SERVICE_PROVIDER"}


def _summary(org) -> str:
    scoring = SupplierScoring.objects.filter(organisation=org).first()
    if scoring is None:
        return "pondération des fournisseurs : à égalité"
    weights = ", ".join(f"{code} {value:.0%}" for code, value in scoring.weights.items())
    return f"pondération des fournisseurs : {weights} (cohérence {scoring.consistency_ratio})"


def _newcomer(org) -> Company | None:
    """Fournisseur local sans livraison sur 12 mois (de préférence Électro-Maintenance du Sahel)."""
    since = timezone.now() - timedelta(days=365)
    delivered = set(
        Receipt.objects.filter(
            purchase_order__organisation=org, received_at__gte=since
        ).values_list("purchase_order__supplier_id", flat=True)
    )
    candidates = [
        company
        for company in Company.objects.filter(organisation=org, currency=org.currency)
        .exclude(status=CompanyStatus.BLOCKED)
        .order_by("code")
        if company.pk not in delivered and OFFER_TYPES & set(company.types or [])
    ]
    preferred = [company for company in candidates if company.name == NEW_SUPPLIER]
    return (preferred or candidates or [None])[0]


def _new_offers(org, buyer) -> int:
    supplier = _newcomer(org)
    if supplier is None:
        return 0
    electrical = Q(category__technical_family="ELECTRICAL") | Q(
        category__parent__technical_family="ELECTRICAL"
    )
    items = (
        Item.objects.filter(
            organisation=org,
            supplier_items__preference_rank=1,
            supplier_items__is_active=True,
        )
        .exclude(supplier_items__supplier=supplier)
        .distinct()
        .order_by("code")
    )
    chosen = list(items.filter(electrical)[:NEW_OFFERS]) or list(items[:NEW_OFFERS])
    created = 0
    for item in chosen:
        main = item.supplier_items.filter(preference_rank=1, is_active=True).first()
        if main is None:
            continue
        rate = ranking.exchange_rate(org, main.currency) if main.currency != org.currency else 1
        if rate is None:
            continue
        price = (main.unit_price * Decimal(rate) * DISCOUNT).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        last_rank = max(row.preference_rank for row in item.supplier_items.all())
        save_supplier_item(
            SupplierItem(
                item=item,
                supplier=supplier,
                supplier_reference=f"EMS-{item.code}",
                unit_price=price,
                currency=org.currency,
                lead_time_days=supplier.total_lead_time_days or 5,
                preference_rank=last_rank + 1,
            ),
            user=buyer,
        )
        created += 1
    return created


@transaction.atomic
def seed_scoring(org: Organisation) -> str:
    """Idempotent : ne fait rien si l'organisation a déjà une pondération."""
    if SupplierScoring.objects.filter(organisation=org).exists():
        return _summary(org)
    buyer = User.objects.filter(organisation=org, email="acheteur@demo.gmao").first()
    with suppressed():
        _new_offers(org, buyer)
        ahp.save(org, DEMO_COMPARISONS, user=buyer)
    return _summary(org)
