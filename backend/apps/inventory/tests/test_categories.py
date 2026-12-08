import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import SiteFactory
from apps.inventory.services import categories, designation

pytestmark = pytest.mark.django_db

URL = "/api/v1/item-categories/"


def test_a_subfamily_inherits_the_attributes_of_its_family(mechanical, bearings):
    mechanical.attributes.create(code="brand", label="Marque", data_type="TEXT", rank=1)
    codes = [attribute.code for attribute in categories.effective_attributes(bearings)]
    assert codes == ["brand", "ref", "d", "D", "B"]
    assert bearings.full_code == "MEC-ROU"
    assert bearings.technical_family == "MECHANICAL"  # héritée de la famille


def test_the_designation_follows_the_template(bearings):
    values = {"ref": "6205-2RS", "d": 25, "D": 52, "B": 15}
    assert designation.build(bearings, values) == "Roulement à billes 6205-2RS 25x52x15"


def test_a_token_without_value_is_dropped(bearings):
    assert designation.build(bearings, {"d": 25, "D": 52, "B": 15}) == (
        "Roulement à billes 25x52x15"
    )


def test_without_template_the_name_is_followed_by_the_designation_attributes(belts):
    values = {"profile": "SPA", "length": 1250, "teeth": True}
    assert designation.build(belts, values) == "Courroie trapézoïdale SPA 1250"


def test_an_unknown_token_is_refused(mechanical):
    with pytest.raises(ValidationError) as error:
        categories.create_category(
            organisation=mechanical.organisation,
            parent=mechanical,
            code="JOI",
            name="Joints",
            designation_template="Joint {diametre}",
        )
    assert error.value.message_dict["designation_template"] == [
        "Élément inconnu dans le gabarit : {diametre}."
    ]


def test_a_subfamily_cannot_be_placed_under_a_subfamily(bearings):
    with pytest.raises(ValidationError) as error:
        categories.create_category(
            organisation=bearings.organisation, parent=bearings, code="X1", name="Trop bas"
        )
    assert "parent" in error.value.message_dict


def test_a_family_needs_its_technical_family(org):
    with pytest.raises(ValidationError) as error:
        categories.create_category(organisation=org, code="MEC", name="Mécanique")
    assert error.value.message_dict["technical_family"] == ["Choisissez la famille technique."]


def test_a_code_is_unique_in_its_family_only(org, mechanical, bearings):
    with pytest.raises(ValidationError):
        categories.create_category(organisation=org, parent=mechanical, code="rou", name="Doublon")
    electrical = categories.create_category(
        organisation=org, code="ELE", name="Électrique", technical_family="ELECTRICAL"
    )
    other = categories.create_category(organisation=org, parent=electrical, code="ROU", name="X")
    assert other.full_code == "ELE-ROU"


def test_an_attribute_code_is_unique_in_the_family_line(mechanical, bearings):
    attribute = mechanical.attributes.model(
        category=mechanical, code="ref", label="Réf.", data_type="TEXT"
    )
    with pytest.raises(ValidationError) as error:
        categories.save_attribute(attribute)
    assert "code" in error.value.message_dict


def test_a_family_with_subfamilies_cannot_be_deleted(mechanical, bearings):
    with pytest.raises(BusinessRuleError) as error:
        categories.delete_category(mechanical)
    assert error.value.code == "has_children"


def test_the_designation_preview_endpoint(api_client, admin, bearings):
    api_client.force_authenticate(admin)
    response = api_client.post(
        f"{URL}{bearings.id}/designation-preview/",
        {"attributes": {"ref": "6205-2RS", "d": "25", "D": "52", "B": "15,0"}},
        format="json",
    )
    assert response.status_code == 200
    assert response.json() == {"designation": "Roulement à billes 6205-2RS 25x52x15"}


def test_the_api_lists_families_with_their_subfamily_attributes(api_client, admin, bearings):
    api_client.force_authenticate(admin)
    rows = api_client.get(URL, {"parent": bearings.parent_id}).json()["results"]
    assert [row["full_code"] for row in rows] == ["MEC-ROU"]
    assert [a["code"] for a in rows[0]["attributes"]] == ["ref", "d", "D", "B"]


def test_a_storekeeper_creates_a_subfamily_with_an_attribute(api_client, make_member, mechanical):
    api_client.force_authenticate(make_member("storekeeper"))
    payload = {"parent": str(mechanical.id), "code": "joi", "name": "Joints"}
    created = api_client.post(URL, payload, format="json")
    assert created.status_code == 201, created.json()
    assert (created.json()["full_code"], created.json()["technical_family"]) == (
        "MEC-JOI",
        "MECHANICAL",
    )
    attribute = api_client.post(
        f"{URL}{created.json()['id']}/attributes/",
        {
            "code": "diameter",
            "label": "Diamètre (mm)",
            "data_type": "NUMBER",
            "in_designation": True,
        },
        format="json",
    )
    assert attribute.status_code == 201, attribute.json()
    assert attribute.json()["in_designation"] is True


def test_a_storekeeper_limited_to_one_site_reads_but_cannot_create(
    api_client, make_member, org, mechanical
):
    api_client.force_authenticate(make_member("storekeeper", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 200
    payload = {"code": "ELE", "name": "Électrique", "technical_family": "ELECTRICAL"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_a_technician_reads_and_a_requester_is_refused(api_client, make_member, mechanical):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get(URL).json()["count"] == 1
    payload = {"code": "ELE", "name": "Électrique", "technical_family": "ELECTRICAL"}
    assert api_client.post(URL, payload, format="json").status_code == 403
    api_client.force_authenticate(make_member("requester"))
    assert api_client.get(URL).status_code == 403


def test_category_changes_are_in_the_history(api_client, admin, mechanical):
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{mechanical.id}/", {"name": "Mécanique générale"}, format="json")
    entries = api_client.get(f"{URL}{mechanical.id}/history/").json()["results"]
    assert entries[0]["action"] == "UPDATE"
