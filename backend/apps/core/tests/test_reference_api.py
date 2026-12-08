import pytest

from apps.core.models import CostCenter, LookupValue, UnitOfMeasure
from apps.core.services.reference_data import ensure_reference_data
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db

LOOKUPS = "/api/v1/lookups/"
UNITS = "/api/v1/units/"
COST_CENTERS = "/api/v1/cost-centers/"


def test_a_new_organisation_receives_the_default_reference_data(org):
    priorities = LookupValue.objects.filter(organisation=org, domain="priority").order_by("rank")
    assert [p.code for p in priorities] == ["P1", "P2", "P3", "P4", "P5"]
    assert (priorities[0].label_fr, priorities[0].color) == ("Urgente", "#dc2626")
    assert UnitOfMeasure.objects.filter(organisation=org, code="pce").exists()


def test_a_deleted_default_value_is_not_recreated(org):
    LookupValue.objects.get(organisation=org, domain="tool", code="NACELLE").delete()
    ensure_reference_data(org)
    assert not LookupValue.objects.filter(organisation=org, domain="tool", code="NACELLE").exists()


def test_lookups_are_filtered_by_domain(api_client, admin):
    api_client.force_authenticate(admin)
    results = api_client.get(LOOKUPS, {"domain": "wo_type"}).json()["results"]
    assert {r["code"] for r in results} == {
        "CORR",
        "PREV",
        "PCOND",
        "PRED",
        "AMEL",
        "REGL",
        "SECU",
        "REPA",  # lot 20.2 : réparation de pièce
    }


def test_the_domains_endpoint_lists_each_list_and_its_categories(api_client, admin):
    api_client.force_authenticate(admin)
    domains = {d["code"]: d for d in api_client.get(f"{LOOKUPS}domains/").json()}
    assert domains["wo_type"]["label"] == "Types d'OT"
    assert [c["code"] for c in domains["priority"]["categories"]] == ["P1", "P2", "P3", "P4", "P5"]


def test_a_category_outside_the_domain_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"domain": "tool", "code": "PALAN", "label_fr": "Palan", "system_category": "CORRECTIVE"}
    errors = api_client.post(LOOKUPS, body, format="json").json()["errors"]
    assert errors["system_category"] == ["Catégorie inconnue pour cette liste."]


def test_a_lookup_code_is_unique_within_its_domain(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"domain": "tool", "code": "nacelle", "label_fr": "Doublon"}
    errors = api_client.post(LOOKUPS, body, format="json").json()["errors"]
    assert errors["code"] == ["Ce code existe déjà dans cette liste."]


def test_a_value_carrying_a_system_category_cannot_be_deleted(api_client, org, admin):
    corrective = LookupValue.objects.get(organisation=org, domain="wo_type", code="CORR")
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{LOOKUPS}{corrective.id}/").json()["code"] == "system_lookup"


def test_a_maintenance_manager_adds_but_cannot_delete_a_value(api_client, make_member):
    api_client.force_authenticate(make_member("maintenance_manager"))

    body = {"domain": "tool", "code": "PALAN", "label_fr": "Palan"}
    created = api_client.post(LOOKUPS, body, format="json")

    assert created.status_code == 201
    assert api_client.delete(f"{LOOKUPS}{created.json()['id']}/").status_code == 403


def test_a_unit_code_is_unique_in_the_organisation(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"code": "kg", "label": "Kilo", "quantity_kind": "MASS"}
    assert api_client.post(UNITS, body, format="json").json()["errors"]["code"] == [
        "Cette unité existe déjà."
    ]


def test_cost_centers_are_limited_to_the_user_sites(api_client, org, make_member):
    sfx, sou = SiteFactory(organisation=org), SiteFactory(organisation=org)
    CostCenter.objects.create(site=sfx, code="CC-PROD", name="Production")
    CostCenter.objects.create(site=sou, code="CC-PROD", name="Production")
    api_client.force_authenticate(make_member("maintenance_manager", site=sfx))

    sites = {c["site"] for c in api_client.get(COST_CENTERS).json()["results"]}

    assert sites == {str(sfx.id)}


def test_a_cost_center_cannot_be_created_on_a_site_outside_the_scope(api_client, org, make_member):
    sfx, sou = SiteFactory(organisation=org), SiteFactory(organisation=org)
    api_client.force_authenticate(make_member("admin", site=sfx))
    body = {"site": str(sou.id), "code": "CC-X", "name": "X"}
    assert "site" in api_client.post(COST_CENTERS, body, format="json").json()["errors"]


def test_a_cost_center_cannot_be_created_on_a_site_of_another_organisation(api_client, admin):
    foreign = SiteFactory(organisation=OrganisationFactory())
    api_client.force_authenticate(admin)
    body = {"site": str(foreign.id), "code": "CC-X", "name": "X"}
    assert "site" in api_client.post(COST_CENTERS, body, format="json").json()["errors"]
