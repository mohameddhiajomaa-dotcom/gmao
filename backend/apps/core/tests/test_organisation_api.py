import pytest

from apps.core.tests.factories import SiteFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/organisation/"


def test_admin_reads_the_organisation_settings(api_client, org, admin):
    api_client.force_authenticate(admin)
    body = api_client.get(URL).json()
    assert (body["code"], body["currency"], body["timezone"]) == (org.code, "TND", "Africa/Tunis")


def test_admin_changes_the_currency_and_the_default_language(api_client, org, admin):
    api_client.force_authenticate(admin)

    response = api_client.patch(URL, {"currency": "eur", "default_language": "en"}, format="json")

    assert response.status_code == 200
    org.refresh_from_db()
    assert (org.currency, org.default_language) == ("EUR", "en")


def test_an_invalid_currency_code_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.patch(URL, {"currency": "EURO"}, format="json").json()
    assert body["errors"]["currency"] == ["Code de devise à trois lettres attendu (ex. TND)."]


def test_an_unknown_timezone_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.patch(URL, {"timezone": "Mars/Base"}, format="json").json()
    assert body["errors"]["timezone"] == ["Fuseau horaire inconnu."]


def test_the_organisation_code_is_read_only(api_client, org, admin):
    api_client.force_authenticate(admin)
    api_client.patch(URL, {"code": "AUTRE"}, format="json")
    org.refresh_from_db()
    assert org.code != "AUTRE"


def test_a_site_limited_admin_reads_but_cannot_change_the_organisation(
    api_client, org, make_member
):
    api_client.force_authenticate(make_member("admin", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 200
    assert api_client.patch(URL, {"name": "X"}, format="json").status_code == 403


def test_a_technician_cannot_read_the_organisation_settings(api_client, org, make_member):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get(URL).status_code == 403
