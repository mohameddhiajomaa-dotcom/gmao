"""Attributs techniques dynamiques : héritage par famille et validation des valeurs (D6)."""

from apps.assets.models import AssetClass, AssetClassAttribute
from apps.assets.services.classes import ancestors
from apps.common.attributes import clean_values


def effective_attributes(asset_class: AssetClass | None) -> list[AssetClassAttribute]:
    """Attributs des familles parentes (racine d'abord) puis les siens, chacun par rang."""
    if asset_class is None:
        return []
    result: list[AssetClassAttribute] = []
    for family in [*ancestors(asset_class), asset_class]:
        result.extend(family.attributes.all())
    return result


def clean_attributes(
    asset_class: AssetClass | None, values: dict | None, *, partial: bool = False
) -> dict:
    """Valeurs des attributs de la famille, converties ; une clé inconnue est ignorée.

    Erreurs sous `attributes.<code>`. Avec `partial`, un attribut obligatoire peut rester vide
    (attributs d'un modèle de machine, exigés à la création de la machine).
    """
    return clean_values(effective_attributes(asset_class), values, partial=partial)
