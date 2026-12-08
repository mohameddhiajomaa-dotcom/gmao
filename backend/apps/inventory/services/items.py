"""Articles du catalogue : code attribué dans la sous-famille, désignation normalisée, unités."""

from collections.abc import Callable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.attributes import clean_values
from apps.common.exceptions import BusinessRuleError
from apps.core.models import ObjectType
from apps.core.services.numbering import next_code
from apps.inventory.models import Item, ReviewStatus
from apps.inventory.services import designation
from apps.inventory.services.categories import effective_attributes

UsageCheck = Callable[[Item], str | None]

# Contrôles enregistrés par les apps qui utilisent les articles (nomenclatures au lot 4.2).
_usage_checks: list[UsageCheck] = []

EDITABLE_FIELDS = {
    "name",
    "category",
    "stock_unit",
    "purchase_unit",
    "purchase_factor",
    "attributes",
    "criticality",
    "is_strategic",
    "is_consumable",
    "is_repairable",
    "stock_policy",
    "tracking",
    "has_expiry",
    "shelf_life_days",
    "storage_conditions",
    "reference_cost",
}


def register_usage_check(check: UsageCheck) -> None:
    if check not in _usage_checks:
        _usage_checks.append(check)


def _check(item: Item) -> None:
    """Contrôles de la fiche ; les caractéristiques sont nettoyées au passage."""
    errors: dict[str, list[str]] = {}
    category = item.category
    if category.parent_id is None or category.organisation_id != item.organisation_id:
        errors["category"] = [_("Choisissez une sous-famille.")]
    for field in ("stock_unit", "purchase_unit"):
        unit = getattr(item, field)
        if unit is not None and unit.organisation_id != item.organisation_id:
            errors[field] = [_("Choisissez une unité de l'organisation.")]
    if item.purchase_unit_id is None:
        item.purchase_factor = 1
    elif item.purchase_factor is None or item.purchase_factor <= 0:
        errors["purchase_factor"] = [_("Le facteur de conversion doit être positif.")]
    if item.shelf_life_days is not None and not item.has_expiry:
        errors["shelf_life_days"] = [_("La durée de conservation suppose une date de péremption.")]
    if item.code:
        duplicate = Item.objects.filter(
            organisation_id=item.organisation_id, code__iexact=item.code
        )
        if not item._state.adding:
            duplicate = duplicate.exclude(pk=item.pk)
        if duplicate.exists():
            errors["code"] = [_("Ce code existe déjà.")]
    if "category" not in errors:
        try:
            item.attributes = clean_values(effective_attributes(category), item.attributes)
        except ValidationError as error:
            errors.update(error.message_dict)
    if errors:
        raise ValidationError(errors)


def _free_code(item: Item) -> str:
    """Prochain numéro de la sous-famille ; un code déjà pris (saisi à la main) est sauté."""
    category = item.category
    taken = Item.all_objects.filter(organisation_id=item.organisation_id)
    while True:
        code = next_code(
            item.organisation_id,
            ObjectType.ITEM,
            scope_key=category.full_code,
            tokens={"FAM": category.parent.code, "SFAM": category.code},
        )
        if not taken.filter(code__iexact=code).exists():
            return code


@transaction.atomic
def create_item(
    *, organisation, category, stock_unit, name: str = "", code: str = "", user=None, **fields
) -> Item:
    item = Item(
        organisation=organisation,
        category=category,
        stock_unit=stock_unit,
        name=(name or "").strip(),
        code=(code or "").strip().upper(),
        created_by=user,
        updated_by=user,
        **fields,
    )
    item.attributes = item.attributes or {}
    _check(item)
    if not item.name:
        item.name = designation.build(category, item.attributes)
    if not item.code:
        item.code = _free_code(item)
    item.save()
    return item


@transaction.atomic
def _tracking_guard(item: Item, new_tracking) -> None:
    """Lot 20.1 (E74) : le suivi par n° de série ne s'ajoute ni ne s'enlève par la fiche tant
    qu'il reste du stock ou des unités ; « Passer au suivi par n° de série » reprend le stock."""
    from apps.inventory.models import Tracking
    from apps.inventory.services.serials import has_stock_or_units

    before = item.tracking
    if item._state.adding or new_tracking == before:
        return
    if Tracking.SERIAL in (before, new_tracking) and has_stock_or_units(item):
        raise ValidationError(
            {
                "tracking": [
                    _("Stock ou unités existants : utilisez « Passer au suivi par n° de série ».")
                ]
            }
        )


def update_item(item: Item, *, user=None, **changes) -> Item:
    """Le code ne change pas, même en changeant de sous-famille ; une désignation vidée est
    reconstruite depuis le gabarit."""
    if "tracking" in changes:
        _tracking_guard(item, changes["tracking"])
    for field, value in changes.items():
        if field not in EDITABLE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(item, field, value.strip() if isinstance(value, str) else value)
    item.attributes = item.attributes or {}
    _check(item)
    if not item.name:
        item.name = designation.build(item.category, item.attributes)
    item.updated_by = user
    item.save()
    return item


@transaction.atomic
def delete_item(item: Item, *, user=None) -> None:
    for check in _usage_checks:
        message = check(item)
        if message:
            raise BusinessRuleError(message, code="in_use")
    item.delete(user=user)


@transaction.atomic
def flag_for_review(items, *, reason: str, user=None) -> int:
    """Règle 12 : articles marqués « à revoir », avec leur motif (journalisés)."""
    count = 0
    for item in items:
        item.review_status = ReviewStatus.TO_REVIEW
        item.review_reason = reason
        item.updated_by = user
        item.save(update_fields=["review_status", "review_reason", "updated_by", "updated_at"])
        count += 1
    return count


@transaction.atomic
def mark_reviewed(item: Item, *, note: str = "", user=None) -> Item:
    """L'article est revu : la note remplace le motif (l'historique garde les deux)."""
    current = Item.objects.select_for_update().get(pk=item.pk)
    if current.review_status != ReviewStatus.TO_REVIEW:
        raise BusinessRuleError(_("Cet article est déjà à jour."), code="not_to_review")
    current.review_status = ReviewStatus.OK
    current.review_reason = (note or "").strip()
    current.updated_by = user
    current.save(update_fields=["review_status", "review_reason", "updated_by", "updated_at"])
    return current
