"""Statut d'une machine ou d'un composant, avec son motif ; la réforme est définitive."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import Asset, AssetStatus
from apps.assets.services import bom
from apps.common.exceptions import BusinessRuleError


def _apply(asset: Asset, status: str, reason: str, now, user) -> None:
    asset.status = status
    asset.status_reason = reason
    asset.status_changed_at = now
    asset.version += 1
    asset.updated_by = user
    asset.save()


@transaction.atomic
def change_status(asset: Asset, status: str, reason: str = "", *, user=None) -> Asset:
    current = Asset.objects.select_for_update().get(pk=asset.pk)
    reason = (reason or "").strip()
    if current.status == AssetStatus.DECOMMISSIONED:
        raise BusinessRuleError(
            _("Une machine réformée ne change plus de statut."), code="already_decommissioned"
        )
    if status == current.status:
        raise BusinessRuleError(_("La machine a déjà ce statut."), code="same_status")
    if status == AssetStatus.DECOMMISSIONED and not reason:
        raise ValidationError({"reason": [_("Indiquez le motif de la réforme.")]})
    now = timezone.now()
    _apply(current, status, reason, now, user)
    if status == AssetStatus.DECOMMISSIONED:
        # Les sous-ensembles et composants encore montés sont réformés avec la machine.
        below = current.descendants().exclude(status=AssetStatus.DECOMMISSIONED)
        for node in below.select_for_update():
            _apply(node, status, reason, now, user)
        # Règle 12 : les pièces que cet arbre était seul à utiliser sont « à revoir ».
        bom.flag_orphan_items(current, user=user)
    return current
