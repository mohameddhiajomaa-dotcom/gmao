"""Références multiples d'un article, équivalences, et recherche par n'importe quelle référence.

Objectif (SPEC 10.1) : identifier qu'une pièce vendue cher par le constructeur est une pièce
standard disponible moins chère ailleurs.
"""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.inventory.models import (
    Interchangeability,
    Item,
    ItemEquivalence,
    ItemReference,
)
from apps.inventory.references import normalize, normalized_expression

SEARCH_LIMIT = 20
REFERENCE_FIELDS = {"reference_type", "company", "reference"}
EQUIVALENCE_FIELDS = {"interchangeability", "two_way", "conditions"}


def _check_reference(ref: ItemReference) -> None:
    errors: dict[str, list[str]] = {}
    ref.reference = (ref.reference or "").strip()
    ref.normalized = normalize(ref.reference)
    if not ref.normalized:
        errors["reference"] = [_("Saisissez la référence.")]
    if ref.company is not None and ref.company.organisation_id != ref.item.organisation_id:
        errors["company"] = [_("Choisissez un tiers de l'organisation.")]
    duplicate = ItemReference.objects.filter(
        item_id=ref.item_id,
        reference_type=ref.reference_type,
        company_id=ref.company_id,
        normalized=ref.normalized,
    )
    if not ref._state.adding:
        duplicate = duplicate.exclude(pk=ref.pk)
    if ref.normalized and duplicate.exists():
        errors["reference"] = [_("Cette référence existe déjà sur l'article.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_reference(
    item: Item, *, reference_type: str, reference: str, company=None, user=None
) -> ItemReference:
    ref = ItemReference(
        item=item,
        reference_type=reference_type,
        reference=reference,
        company=company,
        created_by=user,
        updated_by=user,
    )
    _check_reference(ref)
    ref.save()
    return ref


@transaction.atomic
def update_reference(ref: ItemReference, *, user=None, **changes) -> ItemReference:
    for field, value in changes.items():
        if field not in REFERENCE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(ref, field, value)
    _check_reference(ref)
    ref.updated_by = user
    ref.save()
    return ref


def delete_reference(ref: ItemReference, *, user=None) -> None:
    ref.delete()


def _check_equivalence(equivalence: ItemEquivalence) -> None:
    errors: dict[str, list[str]] = {}
    item, other = equivalence.item, equivalence.equivalent_item
    equivalence.conditions = (equivalence.conditions or "").strip()
    if item.pk == other.pk:
        errors["equivalent_item"] = [_("Un article ne peut pas être son propre équivalent.")]
    elif other.organisation_id != item.organisation_id:
        errors["equivalent_item"] = [_("Choisissez un article de l'organisation.")]
    else:
        same = ItemEquivalence.objects.filter(item=item, equivalent_item=other)
        # L'inverse existe déjà : à double sens, ou la nouvelle le serait.
        reverse = ItemEquivalence.objects.filter(item=other, equivalent_item=item)
        if not equivalence.two_way:
            reverse = reverse.filter(two_way=True)
        if not equivalence._state.adding:
            same = same.exclude(pk=equivalence.pk)
            reverse = reverse.exclude(pk=equivalence.pk)
        if same.exists() or reverse.exists():
            errors["equivalent_item"] = [_("Cette équivalence existe déjà.")]
    if equivalence.interchangeability == Interchangeability.PARTIAL and not equivalence.conditions:
        errors["conditions"] = [_("Précisez les limites de l'équivalence partielle.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_equivalence(
    item: Item,
    *,
    equivalent_item: Item,
    interchangeability: str,
    two_way: bool = False,
    conditions: str = "",
    user=None,
) -> ItemEquivalence:
    equivalence = ItemEquivalence(
        item=item,
        equivalent_item=equivalent_item,
        interchangeability=interchangeability,
        two_way=two_way,
        conditions=conditions,
        validated_by=user,
        created_by=user,
        updated_by=user,
    )
    _check_equivalence(equivalence)
    equivalence.save()
    return equivalence


@transaction.atomic
def update_equivalence(equivalence: ItemEquivalence, *, user=None, **changes) -> ItemEquivalence:
    for field, value in changes.items():
        if field not in EQUIVALENCE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(equivalence, field, value)
    _check_equivalence(equivalence)
    equivalence.validated_by = user or equivalence.validated_by
    equivalence.updated_by = user
    equivalence.save()
    return equivalence


def delete_equivalence(equivalence: ItemEquivalence, *, user=None) -> None:
    equivalence.delete()


def equivalences_touching(item: Item):
    """Lignes d'équivalence de l'article, dans un sens comme dans l'autre ; une ligne dont
    l'autre article est supprimé n'est plus proposée."""
    return (
        ItemEquivalence.objects.filter(Q(item=item) | Q(equivalent_item=item))
        .filter(item__deleted_at__isnull=True, equivalent_item__deleted_at__isnull=True)
        .select_related("item", "equivalent_item", "validated_by")
    )


def equivalents_of(item: Item) -> list[tuple[Item, ItemEquivalence]]:
    """Articles qui peuvent remplacer `item`, avec la ligne d'équivalence."""
    result: list[tuple[Item, ItemEquivalence]] = []
    for row in equivalences_touching(item).order_by("created_at"):
        if row.item_id == item.pk:
            other = row.equivalent_item
        elif row.two_way:
            other = row.item
        else:
            continue
        if other.deleted_at is None:
            result.append((other, row))
    return result


def _matched_reference(item: Item, wanted: str, *, exact: bool) -> ItemReference | None:
    for ref in item.references.all():
        if (ref.normalized == wanted) if exact else (wanted in ref.normalized):
            return ref
    return None


def search(organisation, raw: str) -> list[dict]:
    """Articles dont le code ou une référence vaut `raw` (normalisée) ; à défaut, la
    contiennent (20 au plus). Chaque résultat porte la référence trouvée et les équivalents."""
    wanted = normalize(raw)
    if not wanted:
        return []
    base = (
        Item.objects.filter(organisation=organisation)
        .annotate(normalized_code=normalized_expression("code"))
        .select_related("category", "category__parent", "stock_unit")
        .prefetch_related("references__company")
    )
    exact = True
    found = base.filter(Q(normalized_code=wanted) | Q(references__normalized=wanted))
    if not found.exists():
        exact = False
        found = base.filter(
            Q(normalized_code__contains=wanted) | Q(references__normalized__contains=wanted)
        )
    results = []
    for item in found.distinct().order_by("code")[:SEARCH_LIMIT]:
        by_code = (item.normalized_code == wanted) if exact else (wanted in item.normalized_code)
        ref = None if by_code else _matched_reference(item, wanted, exact=exact)
        results.append(
            {
                "item": item,
                "matched": None
                if ref is None
                else {
                    "reference_type": ref.reference_type,
                    "company_name": ref.company.name if ref.company else "",
                    "reference": ref.reference,
                },
                "references": list(item.references.all()),
                "equivalents": [
                    {
                        "item": other,
                        "interchangeability": row.interchangeability,
                        "two_way": row.two_way,
                        "conditions": row.conditions,
                    }
                    for other, row in equivalents_of(item)
                ],
            }
        )
    return results
