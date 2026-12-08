import pytest

from apps.core.models import AuditLogEntry, Company, CompanyContact
from apps.core.tests.factories import OrganisationFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/companies/"
SCHULER = {"name": "Schuler Pressen GmbH", "types": ["MACHINE_BUILDER"], "country": "DE"}


def contacts_url(company_id) -> str:
    return f"{URL}{company_id}/contacts/"


@pytest.fixture
def buyer(api_client, make_member):
    user = make_member("buyer")
    api_client.force_authenticate(user)
    return user


def create(api_client, **overrides):
    return api_client.post(URL, {**SCHULER, **overrides}, format="json")


def test_a_company_without_code_receives_the_next_number(api_client, buyer):
    codes = [create(api_client, name=name).json()["code"] for name in ("A", "B")]
    assert codes == ["TI-00001", "TI-00002"]


def test_a_foreign_company_is_flagged_as_import(api_client, buyer):
    foreign = create(api_client).json()
    local = create(api_client, name="SKF Tunisie", country="TN").json()
    assert (foreign["is_import"], local["is_import"]) == (True, False)


def test_moving_a_company_abroad_updates_the_import_flag(api_client, buyer):
    local = create(api_client, name="SKF Tunisie", country="TN").json()
    moved = api_client.patch(f"{URL}{local['id']}/", {"country": "IT"}, format="json").json()
    assert moved["is_import"] is True


def test_the_total_lead_time_adds_manufacturing_transport_and_customs(api_client, buyer):
    body = create(api_client, manufacturing_days=60, transport_days=12, customs_days=7).json()
    assert body["total_lead_time_days"] == 79


def test_at_least_one_type_is_required(api_client, buyer):
    assert create(api_client, types=[]).json()["errors"]["types"] == [
        "Choisissez au moins un type."
    ]


def test_companies_are_filtered_by_type(api_client, buyer):
    create(api_client)
    create(api_client, name="Hydraulique Sfax Services", types=["REPAIRER"], country="TN")
    names = [c["name"] for c in api_client.get(URL, {"types": "REPAIRER"}).json()["results"]]
    assert names == ["Hydraulique Sfax Services"]


def test_a_new_company_starts_under_evaluation_and_its_status_is_read_only(api_client, buyer):
    company = create(api_client).json()
    assert company["status"] == "UNDER_EVALUATION"
    patched = api_client.patch(
        f"{URL}{company['id']}/", {"status": "APPROVED"}, format="json"
    ).json()
    assert patched["status"] == "UNDER_EVALUATION"


def test_blocking_requires_a_reason(api_client, buyer):
    company = create(api_client).json()
    errors = api_client.post(f"{URL}{company['id']}/block/", {}, format="json").json()["errors"]
    assert errors["reason"] == ["Indiquez le motif du blocage."]


def test_blocking_keeps_the_reason_and_is_audited(api_client, buyer):
    company = create(api_client).json()

    url = f"{URL}{company['id']}/block/"
    body = api_client.post(url, {"reason": "Livraisons non conformes."}, format="json").json()

    assert (body["status"], body["status_reason"]) == ("BLOCKED", "Livraisons non conformes.")
    entry = AuditLogEntry.objects.filter(object_pk=company["id"], action="UPDATE").latest(
        "timestamp"
    )
    assert entry.changes["status"] == ["UNDER_EVALUATION", "BLOCKED"]
    assert entry.actor == buyer


def test_a_storekeeper_reads_companies_but_cannot_create_one(api_client, make_member):
    api_client.force_authenticate(make_member("storekeeper"))
    assert api_client.get(URL).status_code == 200
    assert create(api_client).status_code == 403


def test_companies_of_another_organisation_are_hidden(api_client, buyer):
    other = Company.objects.create(
        organisation=OrganisationFactory(), code="TI-00001", name="Ailleurs", types=["CARRIER"]
    )
    assert api_client.get(f"{URL}{other.id}/").status_code == 404
    assert api_client.get(contacts_url(other.id)).status_code == 404


def test_contacts_are_managed_under_their_company(api_client, buyer):
    company = create(api_client).json()
    contact = {"full_name": "Jürgen Weber", "role": "AFTER_SALES", "email": "sav@schuler.example"}

    assert api_client.post(contacts_url(company["id"]), contact, format="json").status_code == 201

    names = [c["full_name"] for c in api_client.get(contacts_url(company["id"])).json()["results"]]
    assert names == ["Jürgen Weber"]


def test_a_company_keeps_a_single_primary_contact(api_client, buyer):
    company = create(api_client).json()
    for name, role in (("Anis Gharbi", "COMMERCIAL"), ("Mehdi Sassi", "TECHNICAL")):
        body = {"full_name": name, "role": role, "is_primary": True}
        api_client.post(contacts_url(company["id"]), body, format="json")

    primaries = CompanyContact.objects.filter(company_id=company["id"], is_primary=True)

    assert list(primaries.values_list("full_name", flat=True)) == ["Mehdi Sassi"]


def test_automatic_numbering_skips_a_code_already_taken_by_hand(api_client, buyer):
    create(api_client, name="Manuel", code="TI-00001")

    body = create(api_client, name="Automatique").json()

    assert body["code"] == "TI-00002"
