"""Fournisseurs d'une machine (SAV, contrat, prestataires) et machines d'un tiers."""

from collections import defaultdict

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.assets.models import Asset
from apps.assets.models.suppliers import AssetSupplier
from apps.core.api.base import scope_queryset

MANUFACTURER = "MANUFACTURER"
INTEGRATOR = "INTEGRATOR"


@transaction.atomic
def save_supplier(link: AssetSupplier) -> AssetSupplier:
    errors: dict[str, list[str]] = {}
    if link.company.organisation_id != link.asset.site.organisation_id:
        errors["company"] = [_("Tiers inconnu.")]
    elif link.contact is not None and link.contact.company_id != link.company_id:
        errors["contact"] = [_("Ce contact n'appartient pas à ce tiers.")]
    duplicate = AssetSupplier.objects.filter(
        asset_id=link.asset_id, company_id=link.company_id, role=link.role
    )
    if not link._state.adding:
        duplicate = duplicate.exclude(pk=link.pk)
    if "company" not in errors and duplicate.exists():
        errors["company"] = [_("Ce tiers a déjà ce rôle sur la machine.")]
    if errors:
        raise ValidationError(errors)
    link.save()
    return link


def company_machines(user, company) -> list[dict]:
    """Machines et composants liés au tiers que l'utilisateur peut lire, avec ses rôles."""
    visible = scope_queryset(Asset.objects.select_related("site"), user, "assets.view_asset")
    roles: dict = defaultdict(set)
    links = AssetSupplier.objects.filter(company=company, asset__in=visible)
    for asset_id, role in links.values_list("asset_id", "role"):
        roles[asset_id].add(role)
    for asset_id in visible.filter(manufacturer=company).values_list("id", flat=True):
        roles[asset_id].add(MANUFACTURER)
    for asset_id in visible.filter(integrator=company).values_list("id", flat=True):
        roles[asset_id].add(INTEGRATOR)
    return [
        {
            "id": asset.id,
            "code": asset.code,
            "name": asset.name,
            "node_type": asset.node_type,
            "site_code": asset.site.code,
            "status": asset.status,
            "roles": sorted(roles[asset.id]),
        }
        for asset in visible.filter(id__in=list(roles)).order_by("code")
    ]
