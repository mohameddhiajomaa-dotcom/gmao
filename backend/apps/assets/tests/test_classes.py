import pytest
from django.core.exceptions import ValidationError

from apps.assets.services import attributes, classes
from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db
URL = "/api/v1/asset-classes/"


@pytest.fixture
def press(org):
    family = classes.create_class(
        organisation=org, kind="MACHINE_FAMILY", code="PRS", name="Presse"
    )
    family.attributes.create(
        code="force_t", label="Force (t)", data_type="NUMBER", required=True, rank=1
    )
    return family


@pytest.fixture
def hydraulic(org, press):
    sub = classes.create_class(
        organisation=org,
        kind="MACHINE_FAMILY",
        code="PRS-H",
        name="Presse hydraulique",
        parent=press,
    )
    sub.attributes.create(
        code="fluid", label="Fluide", data_type="CHOICE", choices=["HLP 46", "HLP 68"], rank=1
    )
    return sub


def test_a_subfamily_inherits_its_parents_attributes(hydraulic):
    assert [a.code for a in attributes.effective_attributes(hydraulic)] == ["force_t", "fluid"]


def test_clean_attributes_converts_and_drops_unknown_keys(hydraulic):
    cleaned = attributes.clean_attributes(
        hydraulic, {"force_t": "400", "fluid": "HLP 46", "colour": "bleu"}
    )
    assert cleaned == {"force_t": 400, "fluid": "HLP 46"}


@pytest.mark.parametrize(
    ("values", "code", "message"),
    [
        ({"force_t": "beaucoup"}, "force_t", "Nombre attendu."),
        ({"force_t": 400, "fluid": "Eau"}, "fluid", "Valeur non prévue : Eau."),
        ({"fluid": "HLP 46"}, "force_t", "Ce champ est obligatoire."),
    ],
)
def test_clean_attributes_reports_the_faulty_attribute(hydraulic, values, code, message):
    with pytest.raises(ValidationError) as error:
        attributes.clean_attributes(hydraulic, values)
    assert error.value.message_dict == {f"attributes.{code}": [message]}


def test_bool_and_date_attributes_are_checked(org):
    oven = classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="FOU", name="Four")
    oven.attributes.create(code="atex", label="ATEX", data_type="BOOL", rank=1)
    oven.attributes.create(code="inspected_on", label="Inspection", data_type="DATE", rank=2)
    assert attributes.clean_attributes(oven, {"atex": "oui", "inspected_on": "2026-03-01"}) == {
        "atex": True,
        "inspected_on": "2026-03-01",
    }
    with pytest.raises(ValidationError) as error:
        attributes.clean_attributes(oven, {"atex": "peut-être", "inspected_on": "01/03/2026"})
    assert error.value.message_dict == {
        "attributes.atex": ["Oui ou non attendu."],
        "attributes.inspected_on": ["Date attendue (AAAA-MM-JJ)."],
    }


def test_an_attribute_code_is_unique_in_the_family_line(api_client, admin, hydraulic):
    api_client.force_authenticate(admin)
    response = api_client.post(
        f"{URL}{hydraulic.id}/attributes/",
        {"code": "force_t", "label": "Force", "data_type": "NUMBER"},
        format="json",
    )
    assert response.json()["errors"]["code"] == [
        "Cet attribut existe déjà dans la famille ou une famille parente."
    ]


def test_a_choice_attribute_needs_choices(api_client, admin, press):
    api_client.force_authenticate(admin)
    response = api_client.post(
        f"{URL}{press.id}/attributes/",
        {"code": "drive", "label": "Entraînement", "data_type": "CHOICE"},
        format="json",
    )
    assert response.json()["errors"]["choices"] == ["Indiquez au moins un choix."]


def test_a_subfamily_has_the_kind_of_its_parent(api_client, admin, press):
    api_client.force_authenticate(admin)
    payload = {"kind": "COMPONENT_TYPE", "code": "MOT", "name": "Moteur", "parent": str(press.id)}
    response = api_client.post(URL, payload, format="json")
    assert response.json()["errors"]["parent"] == ["La famille parente doit être du même genre."]


def test_a_family_with_subfamilies_cannot_be_deleted(api_client, admin, hydraulic, press):
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{URL}{press.id}/").json()["code"] == "has_children"


def test_a_manager_creates_a_family_and_a_technician_only_reads(api_client, make_member):
    api_client.force_authenticate(make_member("maintenance_manager"))
    payload = {"kind": "MACHINE_FAMILY", "code": "ROB", "name": "Robot de soudure"}
    assert api_client.post(URL, payload, format="json").status_code == 201
    api_client.force_authenticate(make_member("technician"))
    listed = api_client.get(URL, {"kind": "MACHINE_FAMILY"}).json()["results"]
    assert [c["code"] for c in listed] == ["ROB"]
    payload = {"kind": "MACHINE_FAMILY", "code": "CNC", "name": "CNC"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_a_manager_limited_to_one_site_cannot_write_families(api_client, make_member, org):
    api_client.force_authenticate(
        make_member("maintenance_manager", site=SiteFactory(organisation=org))
    )
    payload = {"kind": "MACHINE_FAMILY", "code": "FOU", "name": "Four"}
    assert api_client.post(URL, payload, format="json").status_code == 403


def test_the_serializer_separates_own_and_inherited_attributes(api_client, admin, hydraulic):
    api_client.force_authenticate(admin)
    body = api_client.get(f"{URL}{hydraulic.id}/").json()
    inherited = [a["code"] for a in body["inherited_attributes"]]
    own = [a["code"] for a in body["attributes"]]
    assert (inherited, own) == (["force_t"], ["fluid"])


def test_family_changes_are_in_the_history(api_client, admin, press):
    api_client.force_authenticate(admin)
    api_client.patch(f"{URL}{press.id}/", {"name": "Presse d'emboutissage"}, format="json")
    entries = api_client.get(f"{URL}{press.id}/history/").json()["results"]
    name = next(change for change in entries[0]["changes"] if change["field"] == "name")
    assert name["new"] == "Presse d'emboutissage"
