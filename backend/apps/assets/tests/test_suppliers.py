import pytest

from apps.assets.models import AssetSupplier
from apps.assets.services import assets
from apps.core.models import Company
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def schuler(org):
    company = Company.objects.create(
        organisation=org, code="TI-00001", name="Schuler", types=["MACHINE_BUILDER"]
    )
    company.contacts.create(
        full_name="Jürgen Weber", role="AFTER_SALES", phone="+49 7161 000 101", is_primary=True
    )
    return company


def suppliers_url(machine) -> str:
    return f"/api/v1/assets/{machine.id}/suppliers/"


def test_a_manager_links_the_after_sales_with_its_contact(
    api_client, make_member, machine, schuler
):
    api_client.force_authenticate(make_member("maintenance_manager"))
    contact = schuler.contacts.get()
    payload = {"company": str(schuler.id), "role": "AFTER_SALES", "contact": str(contact.id)}
    response = api_client.post(suppliers_url(machine), payload, format="json")
    assert response.status_code == 201
    body = response.json()
    assert (body["company_name"], body["contact_name"], body["contact_phone"]) == (
        "Schuler",
        "Jürgen Weber",
        "+49 7161 000 101",
    )
    assert [row["role"] for row in api_client.get(suppliers_url(machine)).json()] == ["AFTER_SALES"]


def test_the_contact_must_belong_to_the_company(api_client, admin, org, machine, schuler):
    other = Company.objects.create(
        organisation=org, code="TI-00002", name="KUKA", types=["MACHINE_BUILDER"]
    )
    api_client.force_authenticate(admin)
    payload = {
        "company": str(other.id),
        "role": "AFTER_SALES",
        "contact": str(schuler.contacts.get().id),
    }
    body = api_client.post(suppliers_url(machine), payload, format="json").json()
    assert body["errors"]["contact"] == ["Ce contact n'appartient pas à ce tiers."]


def test_a_company_of_another_organisation_is_unknown(api_client, admin, machine):
    foreign = Company.objects.create(
        organisation=OrganisationFactory(), code="TI-00001", name="Ailleurs", types=["REPAIRER"]
    )
    api_client.force_authenticate(admin)
    payload = {"company": str(foreign.id), "role": "AFTER_SALES"}
    body = api_client.post(suppliers_url(machine), payload, format="json").json()
    assert "company" in body["errors"]


def test_the_same_role_twice_is_refused(api_client, admin, machine, schuler):
    api_client.force_authenticate(admin)
    payload = {"company": str(schuler.id), "role": "AFTER_SALES"}
    api_client.post(suppliers_url(machine), payload, format="json")
    body = api_client.post(suppliers_url(machine), payload, format="json").json()
    assert body["errors"]["company"] == ["Ce tiers a déjà ce rôle sur la machine."]


def test_a_technician_reads_the_links_but_cannot_add_one(api_client, make_member, machine, schuler):
    AssetSupplier.objects.create(asset=machine, company=schuler, role="AFTER_SALES")
    api_client.force_authenticate(make_member("technician"))
    assert len(api_client.get(suppliers_url(machine)).json()) == 1
    payload = {"company": str(schuler.id), "role": "AUTHORIZED_PROVIDER"}
    assert api_client.post(suppliers_url(machine), payload, format="json").status_code == 403


def test_a_link_is_edited_then_removed(api_client, admin, machine, schuler):
    link = AssetSupplier.objects.create(asset=machine, company=schuler, role="AFTER_SALES")
    api_client.force_authenticate(admin)
    url = f"{suppliers_url(machine)}{link.id}/"
    response = api_client.patch(url, {"notes": "Astreinte 24 h/24"}, format="json")
    assert response.json()["notes"] == "Astreinte 24 h/24"
    assert api_client.delete(url).status_code == 204
    assert not AssetSupplier.objects.exists()


def test_company_machines_lists_every_role(api_client, admin, machine, schuler):
    assets.update_asset(machine, expected_version=1, manufacturer=schuler)
    AssetSupplier.objects.create(asset=machine, company=schuler, role="AFTER_SALES")
    api_client.force_authenticate(admin)
    rows = api_client.get(f"/api/v1/companies/{schuler.id}/machines/").json()["results"]
    assert [(r["code"], r["site_code"], sorted(r["roles"])) for r in rows] == [
        ("PR-400", "SFX", ["AFTER_SALES", "MANUFACTURER"])
    ]


def test_company_machines_respects_the_users_sites(api_client, make_member, org, machine, schuler):
    assets.update_asset(machine, expected_version=1, manufacturer=schuler)
    api_client.force_authenticate(make_member("buyer", site=SiteFactory(organisation=org)))
    assert api_client.get(f"/api/v1/companies/{schuler.id}/machines/").json()["results"] == []
