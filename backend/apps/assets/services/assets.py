"""Machines, sous-ensembles et composants : création, modification, suppression (D14, D16)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import Asset, AssetClassKind, AssetStatus, NodeType
from apps.assets.services.attributes import clean_attributes
from apps.common.exceptions import BusinessRuleError, StaleVersionError

# Champs que modifie une mise à jour ; site, parent, nature et emplacement changent par
# un déplacement, statut et criticité par leurs propres actions.
EDITABLE_FIELDS = {
    "life_alert_pct",
    "code",
    "name",
    "asset_class",
    "manufacturer",
    "manufacturer_ref",
    "model",
    "manufacture_year",
    "serial_number",
    "integrator",
    "supply_voltage_v",
    "installed_power_kw",
    "compressed_air_bar",
    "water_required",
    "length_mm",
    "width_mm",
    "height_mm",
    "weight_kg",
    "nominal_rate_per_hour",
    "shifts_per_day",
    "annual_operating_hours",
    "downtime_cost_per_hour",
    "acquisition_cost",
    "replacement_value",
    "purchase_date",
    "commissioning_date",
    "installed_on",
    "warranty_end",
    "expected_life_value",
    "expected_life_unit",
    "spare_item",
    "attributes",
    "cost_center",
}
FIRST_YEAR = 1900


def root_machine(asset: Asset) -> Asset:
    if asset.node_type == NodeType.MACHINE or not asset.path:
        return asset
    return Asset.all_objects.get(pk=asset.ancestor_ids[0])


def effective_location(asset: Asset):
    return root_machine(asset).location


def _hierarchy_errors(asset: Asset) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {}
    parent = asset.parent
    if asset.node_type == NodeType.MACHINE:
        if parent is not None:
            errors["parent"] = [_("Une machine ne se rattache à aucun parent.")]
    elif parent is None:
        errors["parent"] = [_("Un sous-ensemble ou un composant se rattache à une machine.")]
    elif parent.site_id != asset.site_id:
        errors["parent"] = [_("Le parent doit être sur le même site.")]
    elif asset.node_type == NodeType.SUB_ASSEMBLY and parent.node_type == NodeType.COMPONENT:
        errors["parent"] = [_("Un sous-ensemble ne se place pas sous un composant.")]
    location = asset.location
    if location is not None:
        if asset.node_type != NodeType.MACHINE:
            errors["location"] = [_("Seule une machine est installée sur un emplacement.")]
        elif location.site_id != asset.site_id:
            errors["location"] = [_("L'emplacement doit être sur le site de la machine.")]
    return errors


def _class_errors(asset: Asset) -> dict[str, list[str]]:
    organisation_id = asset.site.organisation_id
    asset_class = asset.asset_class
    if asset.node_type == NodeType.MACHINE:
        expected, message = AssetClassKind.MACHINE_FAMILY, _("Choisissez une famille de machines.")
    else:
        expected, message = AssetClassKind.COMPONENT_TYPE, _("Choisissez un type de composant.")
    if asset_class is None:
        missing = asset.node_type != NodeType.SUB_ASSEMBLY
        return {"asset_class": [message]} if missing else {}
    if asset_class.kind != expected or asset_class.organisation_id != organisation_id:
        return {"asset_class": [message]}
    return {}


def _validate(asset: Asset) -> None:
    errors = _hierarchy_errors(asset)
    errors.update(_class_errors(asset))
    organisation_id = asset.site.organisation_id
    for field in ("manufacturer", "integrator"):
        company = getattr(asset, field)
        if company is not None and company.organisation_id != organisation_id:
            errors[field] = [_("Tiers inconnu.")]
    last_year = timezone.localdate().year + 1
    if asset.manufacture_year is not None and not (
        FIRST_YEAR <= asset.manufacture_year <= last_year
    ):
        errors["manufacture_year"] = [
            _("Année entre %(first)s et %(last)s.") % {"first": FIRST_YEAR, "last": last_year}
        ]
    if asset.expected_life_value is not None and not asset.expected_life_unit:
        errors["expected_life_unit"] = [_("Précisez l'unité de durée de vie.")]
    spare = asset.spare_item
    if spare is not None:
        if asset.node_type != NodeType.COMPONENT:
            errors["spare_item"] = [_("La pièce de remplacement concerne un composant.")]
        elif spare.organisation_id != organisation_id:
            errors["spare_item"] = [_("Choisissez un article du catalogue.")]
    center = asset.cost_center
    if center is not None:
        if asset.node_type != NodeType.MACHINE:
            errors["cost_center"] = [_("Le centre de coût se choisit sur la machine.")]
        elif center.site_id != asset.site_id:
            errors["cost_center"] = [_("Le centre de coût doit être sur le site de la machine.")]
    duplicate = Asset.objects.filter(site_id=asset.site_id, code__iexact=asset.code)
    if not asset._state.adding:
        duplicate = duplicate.exclude(pk=asset.pk)
    if duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur ce site.")]
    if "asset_class" not in errors:
        try:
            asset.attributes = clean_attributes(asset.asset_class, asset.attributes)
        except ValidationError as error:
            errors.update(error.message_dict)
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def create_asset(*, user=None, **fields) -> Asset:
    fields.setdefault("attributes", {})
    asset = Asset(created_by=user, updated_by=user, **fields)
    asset.code = asset.code.strip()
    asset.name = asset.name.strip()
    asset_class = asset.asset_class
    if (
        asset.node_type == NodeType.COMPONENT
        and asset_class is not None
        and asset.expected_life_value is None
    ):
        asset.expected_life_value = asset_class.default_life_value
        asset.expected_life_unit = asset_class.default_life_unit
    _validate(asset)
    asset.save()
    return asset


@transaction.atomic
def update_asset(asset: Asset, *, expected_version: int, user=None, **changes) -> Asset:
    """Applique `changes` si la fiche n'a pas changé depuis la version `expected_version`."""
    unknown = set(changes) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    current = Asset.objects.select_for_update().get(pk=asset.pk)
    if current.version != expected_version:
        raise StaleVersionError()
    if current.status == AssetStatus.DECOMMISSIONED:  # audit, défaut 19
        raise BusinessRuleError(
            _("Machine réformée : sa fiche n'est plus modifiable."), code="decommissioned"
        )
    for field, value in changes.items():
        setattr(current, field, value.strip() if field in {"code", "name"} else value)
    _validate(current)
    current.version += 1
    current.updated_by = user
    current.save()
    return current


@transaction.atomic
def delete_asset(asset: Asset, *, user=None) -> None:
    if asset.children.filter(deleted_at__isnull=True).exists():
        raise BusinessRuleError(
            _("Supprimez d'abord les sous-ensembles et composants."), code="has_children"
        )
    asset.delete(user=user)


def machines_on_location(location) -> str | None:
    count = Asset.objects.filter(location=location).count()
    if count:
        return _("%(count)s machine(s) y sont installées.") % {"count": count}
    return None


def assets_of_class(asset_class) -> str | None:
    count = Asset.objects.filter(asset_class=asset_class).count()
    if count:
        return _("%(count)s machine(s) ou composant(s) l'utilisent.") % {"count": count}
    return None


def templates_of_class(asset_class) -> str | None:
    from apps.assets.models import MachineTemplate, TemplateNode

    if (
        MachineTemplate.objects.filter(asset_class=asset_class).exists()
        or TemplateNode.objects.filter(
            asset_class=asset_class, template__deleted_at__isnull=True
        ).exists()
    ):
        return _("Des modèles de machine l'utilisent.")
    return None
