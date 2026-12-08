import re

import pytest

from apps.core.seed import seed_core
from apps.inventory.models import Item, ItemCategory, ItemEquivalence, ItemReference
from apps.inventory.seed import seed_items
from apps.inventory.services import references

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    return seed_core("Demo-2026!")  # organisation, sites et tiers de démonstration


def test_the_item_seed_creates_150_items_once(org):
    seed_items(org)
    summary = seed_items(org)
    assert summary == "150 articles (7 familles, 21 sous-familles)"
    assert Item.objects.filter(organisation=org).count() == 150
    assert ItemCategory.objects.filter(organisation=org, parent__isnull=True).count() == 7
    assert ItemCategory.objects.filter(organisation=org, parent__isnull=False).count() == 21
    assert all(
        re.fullmatch(r"[A-Z]{3}-[A-Z]{3}-\d{5}", code)
        for code in Item.objects.values_list("code", flat=True)
    )
    assert Item.objects.filter(criticality="VITAL").count() >= 15
    for flag in ("is_strategic", "is_consumable", "is_repairable"):
        assert Item.objects.filter(**{flag: True}).exists()


def test_the_builder_reference_leads_to_the_standard_bearing(org):
    seed_items(org)
    found = references.search(org, "0815-4471")
    assert [row["item"].name for row in found] == ["Roulement à billes 6205-2RS 25x52x15"]
    assert [row["item"].name for row in found[0]["equivalents"]] == [
        "Roulement à billes 6205-2RSR 25x52x15"
    ]
    assert found[0]["matched"]["company_name"] == "Schuler Pressen GmbH"


def test_the_seed_holds_partial_and_one_way_equivalences_and_pm80_items(org):
    seed_items(org)
    partial = ItemEquivalence.objects.filter(interchangeability="PARTIAL")
    assert partial.exists() and all(row.conditions for row in partial)
    assert ItemEquivalence.objects.filter(two_way=False).exists()
    assert ItemReference.objects.filter(reference_type="OEM").count() >= 22
    assert Item.objects.filter(name__endswith="PM-80").count() == 3
    grease = Item.objects.filter(category__code="GRA").first()
    assert (grease.purchase_unit.code, grease.purchase_factor, grease.has_expiry) == (
        "boîte",
        12,
        True,
    )
