"""Champs du filtre sur mesure des articles (bloc 6.3, E62)."""

from django.utils.translation import gettext_lazy as _

from apps.common.conditions import Field, Schema, choices_of, organisation_of, register


def _categories(ctx, search):
    from apps.inventory.models import ItemCategory

    return ItemCategory.objects.filter(organisation_id=organisation_of(ctx)).order_by("code")


def register_conditions() -> None:
    from apps.inventory.models.items import (
        ItemCriticality,
        ReviewStatus,
        StockPolicy,
        SupplyPolicy,
        Tracking,
    )

    item = _("Article")
    register(
        Schema(
            "items",
            [
                Field(
                    "category",
                    _("Famille"),
                    item,
                    "ref",
                    lookup="category",
                    options=_categories,
                    suggest=True,
                ),
                Field(
                    "criticality",
                    _("Criticité"),
                    item,
                    "choice",
                    lookup="criticality",
                    choices=choices_of(ItemCriticality),
                ),
                Field("is_strategic", _("Stratégique"), item, "bool", lookup="is_strategic"),
                Field("is_consumable", _("Consommable"), item, "bool", lookup="is_consumable"),
                Field("is_repairable", _("Réparable"), item, "bool", lookup="is_repairable"),
                Field(
                    "stock_policy",
                    _("Gestion en stock"),
                    item,
                    "choice",
                    lookup="stock_policy",
                    choices=choices_of(StockPolicy),
                ),
                Field(
                    "supply_policy",
                    _("Politique d'approvisionnement"),
                    item,
                    "choice",
                    lookup="supply_policy",
                    choices=choices_of(SupplyPolicy),
                ),
                Field(
                    "tracking",
                    _("Suivi"),
                    item,
                    "choice",
                    lookup="tracking",
                    choices=choices_of(Tracking),
                ),
                Field(
                    "review_status",
                    _("Statut de revue"),
                    item,
                    "choice",
                    lookup="review_status",
                    choices=choices_of(ReviewStatus),
                ),
                Field(
                    "reference_cost",
                    _("Coût de référence"),
                    item,
                    "number",
                    lookup="reference_cost",
                ),
                Field("name", _("Désignation"), item, "text", lookup="name"),
            ],
        )
    )
