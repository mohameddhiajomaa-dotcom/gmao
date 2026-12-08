"""Familles et sous-familles d'articles, leurs caractéristiques et leur gabarit de désignation."""

import re

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.attributes import clean_choices
from apps.common.exceptions import BusinessRuleError
from apps.inventory.models import ItemCategory, ItemCategoryAttribute
from apps.inventory.services.designation import NAME_KEY, tokens

CODE = re.compile(r"[A-Z0-9]{2,10}")
EDITABLE_FIELDS = {"name", "technical_family", "designation_template"}


def effective_attributes(category: ItemCategory) -> list[ItemCategoryAttribute]:
    """Caractéristiques de la famille puis celles de la sous-famille, chacune par rang."""
    result: list[ItemCategoryAttribute] = []
    if category.parent_id is not None:
        result.extend(category.parent.attributes.all())
    if not category._state.adding:
        result.extend(category.attributes.all())
    return result


def _validate(category: ItemCategory) -> None:
    errors: dict[str, list[str]] = {}
    parent = category.parent
    if parent is not None:
        if parent.organisation_id != category.organisation_id or parent.parent_id is not None:
            errors["parent"] = [_("Une sous-famille se range sous une famille.")]
        else:
            category.technical_family = parent.technical_family
    elif not category.technical_family:
        errors["technical_family"] = [_("Choisissez la famille technique.")]
    if not CODE.fullmatch(category.code):
        errors["code"] = [_("De 2 à 10 lettres majuscules ou chiffres.")]
    else:
        duplicate = ItemCategory.objects.filter(
            organisation_id=category.organisation_id,
            parent_id=category.parent_id,
            code=category.code,
        )
        if not category._state.adding:
            duplicate = duplicate.exclude(pk=category.pk)
        if duplicate.exists():
            errors["code"] = [_("Ce code existe déjà.")]
    if "parent" not in errors:
        known = {NAME_KEY} | {attribute.code for attribute in effective_attributes(category)}
        unknown = [token for token in tokens(category.designation_template) if token not in known]
        if unknown:
            errors["designation_template"] = [
                _("Élément inconnu dans le gabarit : {%(token)s}.") % {"token": unknown[0]}
            ]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def create_category(
    *, organisation, code: str, name: str, parent=None, user=None, **fields
) -> ItemCategory:
    category = ItemCategory(
        organisation=organisation,
        parent=parent,
        code=(code or "").strip().upper(),
        name=(name or "").strip(),
        created_by=user,
        updated_by=user,
        **fields,
    )
    category.designation_template = (category.designation_template or "").strip()
    _validate(category)
    category.save()
    return category


@transaction.atomic
def update_category(category: ItemCategory, *, user=None, **changes) -> ItemCategory:
    """Le code et la famille ne changent plus : ils forment le code des articles."""
    for field, value in changes.items():
        if field not in EDITABLE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(category, field, value.strip() if isinstance(value, str) else value)
    _validate(category)
    category.updated_by = user
    category.save()
    if category.parent_id is None:
        # Les sous-familles suivent la famille technique de leur famille.
        category.children.exclude(technical_family=category.technical_family).update(
            technical_family=category.technical_family
        )
    return category


@transaction.atomic
def delete_category(category: ItemCategory, *, user=None) -> None:
    if category.children.filter(deleted_at__isnull=True).exists():
        raise BusinessRuleError(_("Supprimez d'abord les sous-familles."), code="has_children")
    count = category.items.filter(deleted_at__isnull=True).count()
    if count:
        raise BusinessRuleError(
            _("%(count)s article(s) l'utilisent.") % {"count": count}, code="in_use"
        )
    category.delete(user=user)


def _line_ids(category: ItemCategory) -> set:
    """Familles dont les caractéristiques se mêlent : la famille et toutes ses sous-familles."""
    family_id = category.parent_id or category.pk
    children = ItemCategory.objects.filter(parent_id=family_id).values_list("id", flat=True)
    return {family_id, *children}


@transaction.atomic
def save_attribute(attribute: ItemCategoryAttribute) -> ItemCategoryAttribute:
    errors: dict[str, list[str]] = {}
    if attribute.code == NAME_KEY:
        errors["code"] = [_("Ce code est réservé au nom de la sous-famille.")]
    others = ItemCategoryAttribute.objects.filter(
        category_id__in=_line_ids(attribute.category), code=attribute.code
    )
    if not attribute._state.adding:
        others = others.exclude(pk=attribute.pk)
    if others.exists():
        errors["code"] = [_("Cette caractéristique existe déjà dans la famille.")]
    attribute.choices, choices_error = clean_choices(attribute.data_type, attribute.choices)
    if choices_error:
        errors["choices"] = [choices_error]
    if errors:
        raise ValidationError(errors)
    attribute.save()
    return attribute
