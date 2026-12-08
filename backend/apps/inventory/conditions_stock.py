"""Champs du filtre sur mesure de la liste du stock (bloc 5.1, E64)."""

from datetime import timedelta

from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.conditions import Field, Schema, choices_of, organisation_of, register
from apps.inventory.conditions import _categories

SOON_DAYS = 30
ALERTS = [("safety", _("Sous le stock de sécurité")), ("reorder", _("Sous le point de commande"))]


def _warehouses(ctx, search):
    from apps.inventory.models import Warehouse

    rows = Warehouse.objects.filter(site__organisation_id=organisation_of(ctx))
    return (rows.filter(site_id=ctx.site_id) if ctx.site_id else rows).order_by("code")


def _values(key: str, value) -> list[str]:
    from apps.common.conditions import _choices, get_schema

    return _choices(get_schema("stock").field(key), value)


def _family(operator, value, ctx) -> Q:
    from apps.common.conditions import _ids

    ids = _ids(value)
    q = Q(item__category_id__in=ids) | Q(item__category__parent_id__in=ids)
    return q if operator == "in" else ~q


def policy_q(values) -> Q:
    """Politique effective, comme `EFFECTIVE_POLICY` : celle de l'article, sinon la proposée par
    la classification, sinon « à la demande » (non stocké) ou « point de commande »."""
    from apps.inventory.models.items import StockPolicy, SupplyPolicy

    own = ~Q(item__supply_policy="")
    proposed = Q(item__classification__proposed_policy__isnull=False) & ~Q(
        item__classification__proposed_policy=""
    )
    non_stocked = Q(item__stock_policy=StockPolicy.NON_STOCKED)
    q = Q()
    for value in values:
        q |= Q(item__supply_policy=value)
        q |= ~own & Q(item__classification__proposed_policy=value)
        if value == SupplyPolicy.ON_DEMAND:
            q |= ~own & ~proposed & non_stocked
        elif value == SupplyPolicy.REORDER_POINT:
            q |= ~own & ~proposed & ~non_stocked
    return q


def _policy(operator, value, ctx) -> Q:
    q = policy_q(_values("supply_policy", value))
    return q if operator == "in" else ~q


def alert_q(codes) -> Q:
    from apps.inventory.selectors import BELOW_REORDER_POINT, BELOW_SAFETY_STOCK

    q = Q()
    for code in codes:
        q |= BELOW_SAFETY_STOCK if code == "safety" else BELOW_REORDER_POINT
    return q


def _alert(operator, value, ctx) -> Q:
    q = alert_q(_values("alert", value))
    return q if operator == "in" else ~q


def expiring_q(today) -> Q:
    """Un lot en stock qui périme dans les 30 jours (ou déjà périmé)."""
    return Q(
        lots__quantity__gt=0,
        lots__lot__expires_on__isnull=False,
        lots__lot__expires_on__lte=today + timedelta(days=SOON_DAYS),
    )


def _expiring(operator, value, ctx) -> Q:
    q = expiring_q(ctx.today)
    return q if operator == "is_true" else ~q


def _in_stock(operator, value, ctx) -> Q:
    q = Q(qty_on_hand__gt=0)
    return q if operator == "is_true" else ~q


def register_conditions() -> None:
    from apps.inventory.models.items import ItemCriticality, SupplyPolicy

    line = _("Stock")
    register(
        Schema(
            "stock",
            [
                Field(
                    "warehouse",
                    _("Magasin"),
                    line,
                    "ref",
                    lookup="warehouse",
                    options=_warehouses,
                    suggest=True,
                ),
                Field(
                    "category",
                    _("Famille"),
                    line,
                    "ref",
                    q=_family,
                    options=_categories,
                    operators=["in", "not_in"],
                    suggest=True,
                ),
                Field(
                    "criticality",
                    _("Criticité"),
                    line,
                    "choice",
                    lookup="item__criticality",
                    choices=choices_of(ItemCriticality),
                ),
                Field(
                    "supply_policy",
                    _("Politique d'approvisionnement"),
                    line,
                    "choice",
                    q=_policy,
                    choices=choices_of(SupplyPolicy),
                    operators=["in", "not_in"],
                ),
                Field(
                    "alert",
                    _("Alerte de seuil"),
                    line,
                    "choice",
                    q=_alert,
                    choices=ALERTS,
                    operators=["in", "not_in"],
                ),
                Field("in_stock", _("En stock"), line, "bool", q=_in_stock),
                Field(
                    "expiring",
                    _("Lot qui périme sous 30 jours"),
                    line,
                    "bool",
                    q=_expiring,
                    many=True,
                ),
                Field("qty_on_hand", _("Quantité en stock"), line, "number", lookup="qty_on_hand"),
                Field("is_strategic", _("Stratégique"), line, "bool", lookup="item__is_strategic"),
            ],
        )
    )
