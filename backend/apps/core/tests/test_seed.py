import pytest
from django.core.management import CommandError, call_command

from apps.core.models import Company, CostCenter, Organisation, SiteMembership, User
from apps.core.tests.factories import OrganisationFactory

pytestmark = pytest.mark.django_db

ALL_ROLES = {
    "admin",
    "maintenance_manager",
    "planner",
    "team_leader",
    "technician",
    "storekeeper",
    "buyer",
    "hr",
    "requester",
    "management",
    "hse",
}


@pytest.fixture(autouse=True)
def demo_password(settings):
    settings.DEMO_PASSWORD = "Demo-2026!"


def test_seed_creates_the_demo_organisation_sites_and_one_account_per_role():
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    assert set(org.sites.values_list("code", flat=True)) == {"SFX", "SOU"}
    roles = set(
        SiteMembership.objects.filter(user__organisation=org).values_list("role__code", flat=True)
    )
    assert roles == ALL_ROLES
    assert User.objects.get(email="technicien@demo.gmao").check_password("Demo-2026!")


def test_seed_is_idempotent():
    call_command("seed_demo")
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    assert org.sites.count() == 2
    assert User.objects.filter(organisation=org).count() == 11
    assert SiteMembership.objects.filter(user__organisation=org).count() == 11


def test_if_empty_does_nothing_when_an_organisation_already_exists():
    OrganisationFactory()
    call_command("seed_demo", "--if-empty")
    assert not Organisation.objects.filter(code="DEMO").exists()


def test_seed_refuses_to_run_without_a_demo_password(settings):
    settings.DEMO_PASSWORD = ""
    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("seed_demo")


def test_demo_sites_are_located_in_their_governorate():
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    governorates = dict(org.sites.values_list("code", "governorate"))
    assert governorates == {"SFX": "TN-61", "SOU": "TN-51"}


def test_seed_adds_cost_centers_and_fifteen_companies_with_contacts():
    call_command("seed_demo")

    org = Organisation.objects.get(code="DEMO")
    assert CostCenter.objects.filter(site__organisation=org).count() == 6
    companies = Company.objects.filter(organisation=org)
    assert companies.count() == 15
    assert all(company.contacts.filter(is_primary=True).exists() for company in companies)
    assert companies.filter(status="BLOCKED").exclude(status_reason="").count() == 1
    assert companies.filter(status="UNDER_EVALUATION").exists()
    assert companies.filter(is_import=True).exists()


def test_seeding_twice_creates_no_duplicate_company():
    call_command("seed_demo")
    call_command("seed_demo")
    assert Company.objects.filter(organisation__code="DEMO").count() == 15
