from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.db import connection

from apps.common.exceptions import BusinessRuleError
from apps.core.models import UnitOfMeasure
from apps.core.tests.factories import OrganisationFactory
from apps.inventory.services import categories, items
from apps.inventory.tests.conftest import BEARING_6205

pytestmark = pytest.mark.django_db


def _bearing(org, bearings, pce, **fields):
    return items.create_item(
        organisation=org, category=bearings, stock_unit=pce, attributes=BEARING_6205, **fields
    )


def test_an_item_without_code_takes_the_next_number_of_its_subfamily(org, bearings, pce):
    first = _bearing(org, bearings, pce)
    second = _bearing(org, bearings, pce)
    assert (first.code, second.code) == ("MEC-ROU-00001", "MEC-ROU-00002")


def test_a_typed_code_is_skipped_by_the_numbering(org, bearings, pce):
    assert _bearing(org, bearings, pce).code == "MEC-ROU-00001"
    assert _bearing(org, bearings, pce, code="mec-rou-00002").code == "MEC-ROU-00002"
    assert _bearing(org, bearings, pce).code == "MEC-ROU-00003"


def test_a_typed_code_already_taken_is_refused(org, bearings, pce):
    _bearing(org, bearings, pce, code="SKF-6205")
    with pytest.raises(ValidationError) as error:
        _bearing(org, bearings, pce, code="skf-6205")
    assert error.value.message_dict["code"] == ["Ce code existe déjà."]


def test_the_designation_comes_from_the_template_unless_typed(org, bearings, pce):
    assert _bearing(org, bearings, pce).name == "Roulement à billes 6205-2RS 25x52x15"
    assert _bearing(org, bearings, pce, name="Roulement spécial").name == "Roulement spécial"


def test_the_purchase_factor_must_be_positive(org, bearings, pce, box):
    with pytest.raises(ValidationError) as error:
        _bearing(org, bearings, pce, purchase_unit=box, purchase_factor=Decimal("0"))
    assert error.value.message_dict["purchase_factor"] == [
        "Le facteur de conversion doit être positif."
    ]
    item = _bearing(org, bearings, pce, purchase_unit=box, purchase_factor=Decimal("10"))
    assert (item.purchase_unit.code, item.purchase_factor) == ("boîte", Decimal("10"))


def test_without_purchase_unit_the_factor_is_one(org, bearings, pce):
    assert _bearing(org, bearings, pce, purchase_factor=Decimal("12")).purchase_factor == 1


def test_a_shelf_life_needs_an_expiry_date(org, bearings, pce):
    with pytest.raises(ValidationError) as error:
        _bearing(org, bearings, pce, shelf_life_days=365)
    assert error.value.message_dict["shelf_life_days"] == [
        "La durée de conservation suppose une date de péremption."
    ]
    assert _bearing(org, bearings, pce, has_expiry=True, shelf_life_days=365).shelf_life_days


def test_an_invalid_attribute_is_reported_on_its_field(org, bearings, pce):
    with pytest.raises(ValidationError) as error:
        items.create_item(
            organisation=org, category=bearings, stock_unit=pce, attributes={"d": "vingt"}
        )
    assert error.value.message_dict == {"attributes.d": ["Nombre attendu."]}


def test_a_family_is_not_a_category_for_an_item(org, mechanical, pce):
    with pytest.raises(ValidationError) as error:
        items.create_item(organisation=org, category=mechanical, stock_unit=pce, name="X")
    assert error.value.message_dict["category"] == ["Choisissez une sous-famille."]


def test_units_come_from_the_organisation(org, bearings):
    foreign = UnitOfMeasure.objects.get(organisation=OrganisationFactory(), code="pce")
    with pytest.raises(ValidationError) as error:
        items.create_item(organisation=org, category=bearings, stock_unit=foreign, name="X")
    assert "stock_unit" in error.value.message_dict


def test_changing_subfamily_keeps_the_code_and_follows_the_new_attributes(
    org, bearings, belts, pce
):
    belts.attributes.filter(code="profile").update(required=True)
    item = _bearing(org, bearings, pce)
    with pytest.raises(ValidationError) as error:
        items.update_item(item, category=belts)
    assert "attributes.profile" in error.value.message_dict
    item.refresh_from_db()
    moved = items.update_item(item, category=belts, attributes={"profile": "SPA", "ref": "x"})
    assert (moved.code, moved.attributes) == ("MEC-ROU-00001", {"profile": "SPA"})


def test_a_subfamily_used_by_items_cannot_be_deleted(org, bearings, pce):
    _bearing(org, bearings, pce)
    with pytest.raises(BusinessRuleError) as error:
        categories.delete_category(bearings)
    assert error.value.code == "in_use"


def test_a_deleted_item_frees_nothing_but_leaves_the_catalogue(org, bearings, pce):
    item = _bearing(org, bearings, pce)
    items.delete_item(item)
    assert not type(item).objects.filter(pk=item.pk).exists()
    assert _bearing(org, bearings, pce).code == "MEC-ROU-00002"  # un numéro ne resert pas


@pytest.mark.django_db(transaction=True)
def test_simultaneous_creations_never_share_a_code():
    org = OrganisationFactory()
    family = categories.create_category(
        organisation=org, code="MEC", name="Mécanique", technical_family="MECHANICAL"
    )
    sub = categories.create_category(organisation=org, parent=family, code="ROU", name="R")
    pce = UnitOfMeasure.objects.get(organisation=org, code="pce")

    def create(_):
        try:
            return items.create_item(organisation=org, category=sub, stock_unit=pce).code
        finally:
            connection.close()

    with ThreadPoolExecutor(max_workers=6) as pool:
        codes = list(pool.map(create, range(6)))
    assert len(set(codes)) == 6
