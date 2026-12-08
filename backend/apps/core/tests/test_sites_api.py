import pytest

from apps.core.models import Site
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db

URL = "/api/v1/sites/"


@pytest.fixture
def org():
    return OrganisationFactory()


def make_user(org, role_code=None, site=None):
    user = UserFactory(organisation=org)
    if role_code:
        grant(user, role_code, site=site)
    return user


def test_admin_creates_a_site_in_its_organisation(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))

    response = api_client.post(URL, {"code": "sfx", "name": "Usine de Sfax"}, format="json")

    assert response.status_code == 201
    assert response.json()["code"] == "SFX"
    assert Site.objects.get(code="SFX").organisation == org


def test_duplicate_code_returns_a_french_validation_error(api_client, org):
    SiteFactory(organisation=org, code="SFX")
    api_client.force_authenticate(make_user(org, "admin"))

    body = api_client.post(URL, {"code": "SFX", "name": "Doublon"}, format="json").json()

    assert body["type"] == "validation_error"
    assert body["errors"]["code"] == ["Un site avec ce code existe déjà."]


def test_the_code_of_a_deleted_site_can_be_reused(api_client, org):
    SiteFactory(organisation=org, code="SFX").delete()
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "SFX", "name": "Nouveau"}, format="json")
    assert response.status_code == 201


def test_latitude_out_of_range_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "A", "name": "A", "latitude": "120"}, format="json")
    assert response.status_code == 400
    assert "latitude" in response.json()["errors"]


def test_unknown_timezone_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(
        URL, {"code": "A", "name": "A", "timezone": "Mars/Base"}, format="json"
    )
    assert response.json()["errors"]["timezone"] == ["Fuseau horaire inconnu."]


def test_list_only_returns_the_sites_of_the_user_memberships(api_client, org):
    site_a = SiteFactory(organisation=org, code="A")
    SiteFactory(organisation=org, code="B")
    api_client.force_authenticate(make_user(org, "technician", site=site_a))

    codes = [s["code"] for s in api_client.get(URL).json()["results"]]

    assert codes == ["A"]


def test_list_never_returns_sites_of_another_organisation(api_client, org):
    SiteFactory(organisation=org, code="A")
    SiteFactory(organisation=OrganisationFactory(), code="X")
    api_client.force_authenticate(make_user(org, "admin"))

    codes = [s["code"] for s in api_client.get(URL).json()["results"]]

    assert codes == ["A"]


def test_a_site_outside_the_user_scope_is_hidden_with_404(api_client, org):
    site_a = SiteFactory(organisation=org)
    site_b = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "technician", site=site_a))

    response = api_client.get(f"{URL}{site_b.id}/")

    assert response.status_code == 404
    assert response.json()["type"] == "not_found"


def test_a_technician_cannot_create_a_site(api_client, org):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "technician", site=site))

    response = api_client.post(URL, {"code": "N", "name": "N"}, format="json")

    assert response.status_code == 403
    assert response.json()["type"] == "permission_denied"


def test_an_admin_limited_to_one_site_cannot_create_a_site(api_client, org):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "admin", site=site))
    response = api_client.post(URL, {"code": "N", "name": "N"}, format="json")
    assert response.status_code == 403


def test_delete_is_a_soft_delete(api_client, org):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org, "admin"))

    response = api_client.delete(f"{URL}{site.id}/")

    assert response.status_code == 204
    assert Site.all_objects.get(pk=site.pk).deleted_at is not None
    assert api_client.get(URL).json()["count"] == 0


def test_a_user_without_any_role_gets_a_clean_403(api_client, org):
    SiteFactory(organisation=org)
    api_client.force_authenticate(make_user(org))
    response = api_client.get(URL)
    assert response.status_code == 403
    assert set(response.json()) == {"type", "code", "detail", "errors"}


def test_unauthenticated_requests_use_the_standard_error_format(api_client):
    response = api_client.get(URL)
    assert response.status_code == 401
    assert response.json()["type"] == "authentication_error"


def test_list_is_paginated(api_client, org):
    SiteFactory.create_batch(30, organisation=org)
    api_client.force_authenticate(make_user(org, "admin"))

    first_page = api_client.get(URL).json()
    big_page = api_client.get(URL, {"page_size": 50}).json()

    assert first_page["count"] == 30
    assert len(first_page["results"]) == 25
    assert first_page["next"]
    assert len(big_page["results"]) == 30


def test_search_filters_by_code_or_name(api_client, org):
    SiteFactory(organisation=org, code="SFX", name="Usine de Sfax")
    SiteFactory(organisation=org, code="SOU", name="Usine de Sousse")
    api_client.force_authenticate(make_user(org, "admin"))

    codes = [s["code"] for s in api_client.get(URL, {"search": "sfax"}).json()["results"]]

    assert codes == ["SFX"]


def test_an_unknown_country_code_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(URL, {"code": "A", "name": "A", "country": "XX"}, format="json")
    assert response.status_code == 400
    assert "country" in response.json()["errors"]


def test_a_tunisian_site_records_its_governorate(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))

    response = api_client.post(
        URL,
        {"code": "MAH", "name": "Usine de Mahdia", "country": "TN", "governorate": "TN-53"},
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["governorate"] == "TN-53"


def test_an_unknown_governorate_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(
        URL, {"code": "A", "name": "A", "governorate": "TN-99"}, format="json"
    )
    assert response.status_code == 400
    assert "governorate" in response.json()["errors"]


def test_a_governorate_is_refused_for_a_site_outside_tunisia(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))

    body = api_client.post(
        URL, {"code": "LYO", "name": "Lyon", "country": "FR", "governorate": "TN-61"}, format="json"
    ).json()

    assert body["errors"]["governorate"] == [
        "Le gouvernorat ne s'applique qu'aux sites situés en Tunisie."
    ]


def test_moving_a_site_abroad_keeps_the_governorate_rule(api_client, org):
    site = SiteFactory(organisation=org, governorate="TN-61")
    api_client.force_authenticate(make_user(org, "admin"))

    response = api_client.patch(f"{URL}{site.id}/", {"country": "FR"}, format="json")

    assert response.status_code == 400
    assert "governorate" in response.json()["errors"]


def test_a_new_site_is_a_plant_by_default(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    body = api_client.post(URL, {"code": "SFX", "name": "Usine de Sfax"}, format="json").json()
    assert body["site_type"] == "PLANT"


def test_an_unknown_site_type_is_rejected(api_client, org):
    api_client.force_authenticate(make_user(org, "admin"))
    response = api_client.post(
        URL, {"code": "A", "name": "A", "site_type": "CASTLE"}, format="json"
    )
    assert "site_type" in response.json()["errors"]


def test_sites_are_filtered_by_type(api_client, org):
    SiteFactory(organisation=org, code="SFX")
    SiteFactory(organisation=org, code="DEP", site_type="WAREHOUSE")
    api_client.force_authenticate(make_user(org, "admin"))

    codes = [s["code"] for s in api_client.get(URL, {"site_type": "WAREHOUSE"}).json()["results"]]

    assert codes == ["DEP"]
