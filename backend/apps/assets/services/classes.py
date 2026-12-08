"""Familles de machines et types de composants, avec leurs attributs dynamiques."""

from collections.abc import Callable
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.assets.models import AssetClass, AssetClassAttribute
from apps.common.attributes import clean_choices
from apps.common.exceptions import BusinessRuleError

UsageCheck = Callable[[AssetClass], str | None]

# Contrôles enregistrés par les modèles qui utilisent une famille (machines, modèles…).
_usage_checks: list[UsageCheck] = []

EDITABLE_FIELDS = {"code", "name", "description", "default_life_value", "default_life_unit"}


def register_usage_check(check: UsageCheck) -> None:
    _usage_checks.append(check)


def ancestors(asset_class: AssetClass) -> list[AssetClass]:
    """Familles parentes, racine d'abord (petite table : lecture en boucle)."""
    chain: list[AssetClass] = []
    node = asset_class.parent
    while node is not None and node not in chain:
        chain.append(node)
        node = node.parent
    return list(reversed(chain))


def descendant_ids(asset_class: AssetClass) -> set[UUID]:
    """La famille et toutes ses sous-familles vivantes."""
    found = {asset_class.pk}
    frontier = {asset_class.pk}
    while frontier:
        frontier = (
            set(AssetClass.objects.filter(parent_id__in=frontier).values_list("id", flat=True))
            - found
        )
        found |= frontier
    return found


def _validate(asset_class: AssetClass) -> None:
    errors: dict[str, list[str]] = {}
    parent = asset_class.parent
    if parent is not None:
        if parent.organisation_id != asset_class.organisation_id or parent.kind != asset_class.kind:
            errors["parent"] = [_("La famille parente doit être du même genre.")]
        elif asset_class.pk and parent.pk in descendant_ids(asset_class):
            errors["parent"] = [
                _(
                    "Une famille ne peut pas être placée sous elle-même "
                    "ou sous l'une de ses sous-familles."
                )
            ]
    if asset_class.default_life_value is not None and not asset_class.default_life_unit:
        errors["default_life_unit"] = [_("Précisez l'unité de durée de vie.")]
    duplicate = AssetClass.objects.filter(
        organisation_id=asset_class.organisation_id,
        kind=asset_class.kind,
        code__iexact=asset_class.code,
    )
    if not asset_class._state.adding:
        duplicate = duplicate.exclude(pk=asset_class.pk)
    if duplicate.exists():
        errors["code"] = [_("Ce code existe déjà.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def create_class(
    *, organisation, kind: str, code: str, name: str, parent=None, user=None, **fields
) -> AssetClass:
    asset_class = AssetClass(
        organisation=organisation,
        kind=kind,
        code=code.strip(),
        name=name.strip(),
        parent=parent,
        created_by=user,
        updated_by=user,
        **fields,
    )
    _validate(asset_class)
    asset_class.save()
    return asset_class


@transaction.atomic
def update_class(asset_class: AssetClass, *, user=None, **changes) -> AssetClass:
    for field, value in changes.items():
        if field not in EDITABLE_FIELDS | {"parent"}:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(asset_class, field, value)
    _validate(asset_class)
    asset_class.updated_by = user
    asset_class.save()
    return asset_class


@transaction.atomic
def delete_class(asset_class: AssetClass, *, user=None) -> None:
    if asset_class.children.filter(deleted_at__isnull=True).exists():
        raise BusinessRuleError(_("Supprimez d'abord les sous-familles."), code="has_children")
    for check in _usage_checks:
        message = check(asset_class)
        if message:
            raise BusinessRuleError(message, code="in_use")
    asset_class.delete(user=user)


def _line_ids(asset_class: AssetClass) -> set[UUID]:
    """Familles dont les attributs se mêlent à ceux de celle-ci : ancêtres et descendants."""
    return {family.pk for family in ancestors(asset_class)} | descendant_ids(asset_class)


@transaction.atomic
def save_attribute(attribute: AssetClassAttribute) -> AssetClassAttribute:
    errors: dict[str, list[str]] = {}
    others = AssetClassAttribute.objects.filter(
        asset_class_id__in=_line_ids(attribute.asset_class), code=attribute.code
    )
    if not attribute._state.adding:
        others = others.exclude(pk=attribute.pk)
    if others.exists():
        errors["code"] = [_("Cet attribut existe déjà dans la famille ou une famille parente.")]
    attribute.choices, choices_error = clean_choices(attribute.data_type, attribute.choices)
    if choices_error:
        errors["choices"] = [choices_error]
    if errors:
        raise ValidationError(errors)
    attribute.save()
    return attribute
