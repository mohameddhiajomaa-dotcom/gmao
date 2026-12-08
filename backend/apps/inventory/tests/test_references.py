import pytest
from django.core.exceptions import ValidationError

from apps.core.models import Company, UnitOfMeasure
from apps.core.tests.factories import OrganisationFactory
from apps.inventory.references import normalize
from apps.inventory.services import categories, items, references
from apps.inventory.tests.conftest import BEARING_6205

pytestmark = pytest.mark.django_db

URL = "/api/v1/items/"


def _company(org, code, name, types):
    return Company.objects.create(organisation=org, code=code, name=name, types=types)


@pytest.fixture
def makers(org):
    return {
        "SKF": _company(org, "TI-00001", "SKF", ["COMPONENT_MANUFACTURER"]),
        "FAG": _company(org, "TI-00002", "Schaeffler FAG", ["COMPONENT_MANUFACTURER"]),
        "Schuler": _company(org, "TI-00003", "Schuler Pressen GmbH", ["MACHINE_BUILDER"]),
    }


@pytest.fixture
def skf(org, bearings, pce, makers):
    item = items.create_item(
        organisation=org, category=bearings, stock_unit=pce, attributes=BEARING_6205
    )
    references.add_reference(
        item, reference_type="OEM", reference="6205-2RSH", company=makers["SKF"]
    )
    references.add_reference(
        item, reference_type="MACHINE_BUILDER", reference="0815-4471", company=makers["Schuler"]
    )
    return item


@pytest.fixture
def fag(org, bearings, pce, makers, skf):
    item = items.create_item(
        organisation=org,
        category=bearings,
        stock_unit=pce,
        attributes={**BEARING_6205, "ref": "6205-2RSR"},
    )
    references.add_reference(
        item, reference_type="OEM", reference="6205-2RSR", company=makers["FAG"]
    )
    references.add_equivalence(skf, equivalent_item=item, interchangeability="TOTAL", two_way=True)
    return item


@pytest.mark.parametrize("raw", ["6205-2RS", "6205 2rs", "62052RS", " 6205.2rs/", "6205_2RS"])
def test_a_reference_is_normalised(raw):
    assert normalize(raw) == "62052RS"


def test_a_reference_typed_another_way_finds_the_item(org, skf):
    found = references.search(org, "6205 2rsh")
    assert [row["item"] for row in found] == [skf]
    assert found[0]["matched"]["reference_type"] == "OEM"


def test_the_builder_reference_leads_to_the_standard_part_and_its_equivalent(org, skf, fag):
    found = references.search(org, "0815-4471")
    assert [row["item"] for row in found] == [skf]
    assert found[0]["matched"]["company_name"] == "Schuler Pressen GmbH"
    assert [row["item"] for row in found[0]["equivalents"]] == [fag]
    # Dans les deux sens : le roulement FAG mène aussi au SKF.
    assert [row["item"] for row in references.search(org, "6205-2RSR")[0]["equivalents"]] == [skf]


def test_the_internal_code_is_also_a_reference(org, skf):
    found = references.search(org, skf.code.lower().replace("-", " "))
    assert [row["item"] for row in found] == [skf]
    assert found[0]["matched"] is None


def test_a_one_way_equivalence_only_works_in_its_direction(org, bearings, pce, skf):
    substitute = items.create_item(organisation=org, category=bearings, stock_unit=pce, name="B")
    references.add_equivalence(skf, equivalent_item=substitute, interchangeability="TOTAL")
    assert [other for other, _ in references.equivalents_of(skf)] == [substitute]
    assert references.equivalents_of(substitute) == []


def test_a_partial_equivalence_needs_its_conditions(org, bearings, pce, skf):
    other = items.create_item(organisation=org, category=bearings, stock_unit=pce, name="C")
    with pytest.raises(ValidationError) as error:
        references.add_equivalence(skf, equivalent_item=other, interchangeability="PARTIAL")
    assert error.value.message_dict == {
        "conditions": ["Précisez les limites de l'équivalence partielle."]
    }


def test_an_item_is_not_its_own_equivalent(skf):
    with pytest.raises(ValidationError) as error:
        references.add_equivalence(skf, equivalent_item=skf, interchangeability="TOTAL")
    assert error.value.message_dict["equivalent_item"] == [
        "Un article ne peut pas être son propre équivalent."
    ]


def test_a_duplicate_equivalence_is_refused_in_both_directions(skf, fag):
    for item, other in ((skf, fag), (fag, skf)):
        with pytest.raises(ValidationError) as error:
            references.add_equivalence(item, equivalent_item=other, interchangeability="TOTAL")
        assert error.value.message_dict["equivalent_item"] == ["Cette équivalence existe déjà."]


def test_an_equivalent_comes_from_the_same_organisation(skf):
    foreign_org = OrganisationFactory()
    family = categories.create_category(
        organisation=foreign_org, code="MEC", name="M", technical_family="MECHANICAL"
    )
    sub = categories.create_category(organisation=foreign_org, parent=family, code="ROU", name="R")
    foreign = items.create_item(
        organisation=foreign_org,
        category=sub,
        stock_unit=UnitOfMeasure.objects.get(organisation=foreign_org, code="pce"),
    )
    with pytest.raises(ValidationError):
        references.add_equivalence(skf, equivalent_item=foreign, interchangeability="TOTAL")


def test_a_duplicate_reference_is_refused(skf, makers):
    with pytest.raises(ValidationError) as error:
        references.add_reference(
            skf, reference_type="OEM", reference="6205 2rsh", company=makers["SKF"]
        )
    assert error.value.message_dict["reference"] == ["Cette référence existe déjà sur l'article."]


def test_without_exact_match_the_search_returns_partial_matches(org, skf, fag):
    found = references.search(org, "6205")
    assert {row["item"].pk for row in found} == {skf.pk, fag.pk}


def test_the_by_reference_endpoint(api_client, admin, skf, fag):
    api_client.force_authenticate(admin)
    body = api_client.get(f"{URL}by-reference/", {"ref": "0815 4471"}).json()
    assert [row["item"]["code"] for row in body] == [skf.code]
    assert body[0]["matched"]["reference"] == "0815-4471"
    assert [row["item"]["code"] for row in body[0]["equivalents"]] == [fag.code]
    assert {ref["reference"] for ref in body[0]["references"]} == {"6205-2RSH", "0815-4471"}


def test_the_item_sheet_lists_its_references(api_client, admin, skf):
    api_client.force_authenticate(admin)
    body = api_client.get(f"{URL}{skf.id}/").json()
    assert [(r["reference_type"], r["company_name"]) for r in body["references"]] == [
        ("OEM", "SKF"),
        ("MACHINE_BUILDER", "Schuler Pressen GmbH"),
    ]


def test_a_buyer_adds_a_supplier_reference_but_no_equivalence(
    api_client, make_member, skf, fag, makers
):
    api_client.force_authenticate(make_member("buyer"))
    response = api_client.post(
        f"{URL}{skf.id}/references/",
        {"reference_type": "SUPPLIER", "reference": "ROU-6205", "company": str(makers["FAG"].id)},
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["normalized"] == "ROU6205"
    other = api_client.post(
        f"{URL}{fag.id}/equivalences/",
        {"equivalent_item": str(skf.id), "interchangeability": "TOTAL"},
        format="json",
    )
    assert other.status_code == 403


def test_a_technician_changes_neither_references_nor_equivalences(api_client, make_member, skf):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(f"{URL}{skf.id}/references/").status_code == 200
    payload = {"reference_type": "OTHER", "reference": "X"}
    assert api_client.post(f"{URL}{skf.id}/references/", payload, format="json").status_code == 403


def test_the_equivalences_tab_shows_both_directions(api_client, admin, skf, fag):
    api_client.force_authenticate(admin)
    rows = api_client.get(f"{URL}{fag.id}/equivalences/").json()
    assert [(r["equivalent_code"], r["can_replace_this"], r["this_replaces"]) for r in rows] == [
        (skf.code, True, True)
    ]


def test_a_deleted_item_leaves_the_equivalences_of_the_other(api_client, admin, org, skf, fag):
    items.delete_item(fag)
    assert references.equivalents_of(skf) == []
    api_client.force_authenticate(admin)
    assert api_client.get(f"{URL}{skf.id}/equivalences/").json() == []
    assert references.search(org, "0815-4471")[0]["equivalents"] == []


def test_a_manager_adds_a_partial_equivalence_through_the_api(
    api_client, admin, org, bearings, pce, skf
):
    seal = items.create_item(organisation=org, category=bearings, stock_unit=pce, name="Joint")
    api_client.force_authenticate(admin)
    response = api_client.post(
        f"{URL}{skf.id}/equivalences/",
        {
            "equivalent_item": str(seal.id),
            "interchangeability": "PARTIAL",
            "conditions": "Vitesse < 3 000 tr/min",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["validated_by_name"]


def test_the_global_search_finds_an_item_by_its_builder_reference(api_client, admin, skf):
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "0815-4471", "types": "item_references"})
    assert [row["link"] for row in results.json()] == [f"/items/{skf.id}"]
