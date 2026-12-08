"""Déplacement d'une machine (emplacement) ou d'un composant (parent), historisé (règle 6)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy

from apps.assets.models import Asset, AssetStatus, NodeType
from apps.assets.models.movements import AssetMovement
from apps.common.exceptions import BusinessRuleError
from apps.common.tree import rebase

SAME_SITE = gettext_lazy("Le déplacement reste sur le site de la machine.")


def _same_place():
    return BusinessRuleError(_("La machine est déjà à cet endroit."), code="same_location")


def _move_machine(asset: Asset, location) -> dict:
    if location is ...:
        raise ValidationError({"location": [_("Indiquez le nouvel emplacement.")]})
    if location is not None and location.site_id != asset.site_id:
        raise ValidationError({"location": [str(SAME_SITE)]})
    if (location.pk if location else None) == asset.location_id:
        raise _same_place()
    trace = {"from_location": asset.location, "to_location": location}
    asset.location = location
    return trace


def _move_node(asset: Asset, parent) -> dict:
    if parent is ... or parent is None:
        raise ValidationError({"parent": [_("Indiquez le nouveau parent.")]})
    if parent.site_id != asset.site_id:
        raise ValidationError({"parent": [str(SAME_SITE)]})
    if parent.pk == asset.pk or parent.path.startswith(asset.path):
        raise ValidationError(
            {
                "parent": [
                    _(
                        "Un élément ne peut pas être placé sous lui-même "
                        "ou sous l'un de ses descendants."
                    )
                ]
            }
        )
    if asset.node_type == NodeType.SUB_ASSEMBLY and parent.node_type == NodeType.COMPONENT:
        raise ValidationError(
            {"parent": [_("Un sous-ensemble ne se place pas sous un composant.")]}
        )
    if parent.pk == asset.parent_id:
        raise _same_place()
    trace = {"from_parent": asset.parent, "to_parent": parent}
    rebase(asset, parent)
    return trace


@transaction.atomic
def move_asset(
    asset: Asset, *, location=..., parent=..., reason: str = "", user=None
) -> AssetMovement:
    """Déplace `asset`. `...` = argument non fourni ; `location=None` = machine désinstallée."""
    current = Asset.objects.select_for_update().get(pk=asset.pk)
    if current.status == AssetStatus.DECOMMISSIONED:
        raise BusinessRuleError(
            _("Une machine réformée ne se déplace plus."), code="decommissioned"
        )
    if current.node_type == NodeType.MACHINE:
        if parent is not ...:
            raise ValidationError({"parent": [_("Une machine ne se rattache à aucun parent.")]})
        trace = _move_machine(current, location)
    else:
        if location is not ...:
            raise ValidationError(
                {"location": [_("Seule une machine est installée sur un emplacement.")]}
            )
        trace = _move_node(current, parent)
    current.version += 1
    current.updated_by = user
    current.save()
    if current.node_type == NodeType.MACHINE:
        from apps.assets.services.positions import close_if_left

        close_if_left(current, user=user)
    return AssetMovement.objects.create(
        asset=current,
        moved_by=user,
        reason=(reason or "").strip(),
        created_by=user,
        updated_by=user,
        **trace,
    )
