"""Lectures partagées du stock : lignes sous leurs seuils (lot 11.3, retours du 2026-11-16).

« Sous le point de commande » = disponible + en commande < point de commande appliqué (comme la
règle 9) ; « sous le stock de sécurité » = disponible < stock de sécurité appliqué (> 0)."""

from django.db.models import BooleanField, Case, F, Q, QuerySet, Value, When

AVAILABLE = F("qty_on_hand") - F("qty_reserved")
POSITION = AVAILABLE + F("qty_on_order")
BELOW_REORDER_POINT = Q(replenishment__reorder_point__isnull=False) & Q(
    replenishment__reorder_point__gt=POSITION
)
BELOW_SAFETY_STOCK = Q(replenishment__safety_stock__gt=0) & Q(
    replenishment__safety_stock__gt=AVAILABLE
)


def below_thresholds(queryset: QuerySet) -> QuerySet:
    """Lignes sous le point de commande ou sous le stock de sécurité, annotées
    `is_below_reorder_point` et `is_below_safety_stock`."""
    return queryset.filter(BELOW_REORDER_POINT | BELOW_SAFETY_STOCK).annotate(
        is_below_reorder_point=Case(
            When(BELOW_REORDER_POINT, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
        is_below_safety_stock=Case(
            When(BELOW_SAFETY_STOCK, then=Value(True)),
            default=Value(False),
            output_field=BooleanField(),
        ),
    )
