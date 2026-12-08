import pytest

from apps.core.tests.factories import (
    DEFAULT_PASSWORD,
    OrganisationFactory,
    SiteFactory,
    UserFactory,
    grant,
)

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/me/"
COOKIE = "gmao_refresh"


def login(client, email, password=DEFAULT_PASSWORD):
    return client.post(LOGIN, {"email": email, "password": password}, format="json")


def test_login_returns_access_token_and_sets_httponly_refresh_cookie(api_client):
    user = UserFactory()

    response = login(api_client, user.email)

    assert response.status_code == 200
    body = response.json()
    assert body["access"]
    assert "refresh" not in body
    assert body["user"]["email"] == user.email
    cookie = response.cookies[COOKIE]
    assert cookie["httponly"]
    assert cookie["samesite"] == "Strict"
    assert cookie["path"] == "/api/v1/auth/"


def test_login_accepts_an_email_typed_with_uppercase(api_client):
    UserFactory(email="amira@example.com")
    assert login(api_client, "Amira@Example.COM").status_code == 200


def test_login_with_wrong_password_is_rejected_in_french(api_client):
    user = UserFactory()
    response = login(api_client, user.email, "mauvais-mot-de-passe")
    assert response.status_code == 401
    assert response.json()["detail"] == "Identifiants invalides."


def test_login_of_an_inactive_user_is_rejected(api_client):
    user = UserFactory(is_active=False)
    assert login(api_client, user.email).status_code == 401


def test_login_is_throttled_after_five_attempts(api_client):
    user = UserFactory()
    for _ in range(5):
        assert login(api_client, user.email, "mauvais").status_code == 401
    assert login(api_client, user.email, "mauvais").status_code == 429


def test_refresh_returns_a_new_access_token_and_rotates_the_cookie(api_client):
    user = UserFactory()
    login(api_client, user.email)
    old_refresh = api_client.cookies[COOKIE].value

    response = api_client.post(REFRESH)

    assert response.status_code == 200
    assert response.json()["access"]
    assert response.cookies[COOKIE].value != old_refresh
    api_client.cookies[COOKIE] = old_refresh
    assert api_client.post(REFRESH).status_code == 401


def test_refresh_without_cookie_is_rejected(api_client):
    assert api_client.post(REFRESH).status_code == 401


def test_refresh_is_rejected_once_the_user_is_deactivated(api_client):
    user = UserFactory()
    login(api_client, user.email)
    user.is_active = False
    user.save(update_fields=["is_active"])
    assert api_client.post(REFRESH).status_code == 401


def test_refresh_from_a_foreign_origin_is_rejected(api_client):
    user = UserFactory()
    login(api_client, user.email)
    response = api_client.post(REFRESH, HTTP_ORIGIN="https://evil.example")
    assert response.status_code == 403


def test_logout_blacklists_the_refresh_token_and_clears_the_cookie(api_client):
    user = UserFactory()
    login(api_client, user.email)
    old_refresh = api_client.cookies[COOKIE].value

    response = api_client.post(LOGOUT)

    assert response.status_code == 204
    assert response.cookies[COOKIE].value == ""
    api_client.cookies[COOKIE] = old_refresh
    assert api_client.post(REFRESH).status_code == 401


def test_me_requires_authentication(api_client):
    assert api_client.get(ME).status_code == 401


def test_me_returns_profile_sites_roles_and_permissions(api_client):
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    api_client.force_authenticate(user)

    data = api_client.get(ME).json()

    assert data["email"] == user.email
    assert data["organisation"]["currency"] == "TND"
    assert [s["code"] for s in data["sites"]] == [site.code]
    assert data["roles"] == [{"code": "technician", "name": "Technicien", "site_id": str(site.id)}]
    assert "core.view_site" in data["permissions"][str(site.id)]


def test_me_for_a_user_without_any_role_has_no_site(api_client):
    api_client.force_authenticate(UserFactory())
    data = api_client.get(ME).json()
    assert data["sites"] == []
    assert data["roles"] == []
    assert data["permissions"] == {}


def test_me_lists_every_site_of_the_organisation_for_an_organisation_wide_role(api_client):
    site_a = SiteFactory(code="A")
    SiteFactory(code="B", organisation=site_a.organisation)
    SiteFactory(code="X", organisation=OrganisationFactory())
    user = UserFactory(organisation=site_a.organisation)
    grant(user, "admin", site=None)
    api_client.force_authenticate(user)

    codes = [s["code"] for s in api_client.get(ME).json()["sites"]]

    assert codes == ["A", "B"]


def test_patch_me_updates_language_and_rejects_a_foreign_default_site(api_client):
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    api_client.force_authenticate(user)

    ok = api_client.patch(ME, {"language": "en", "default_site": str(site.id)}, format="json")
    foreign = api_client.patch(ME, {"default_site": str(SiteFactory().id)}, format="json")

    assert ok.status_code == 200
    assert ok.json()["language"] == "en"
    assert foreign.status_code == 400


def test_login_throttle_ignores_a_spoofed_forwarded_for_header(api_client):
    user = UserFactory()
    body = {"email": user.email, "password": "mauvais"}
    for i in range(5):
        response = api_client.post(LOGIN, body, format="json", HTTP_X_FORWARDED_FOR=f"10.0.0.{i}")
        assert response.status_code == 401
    response = api_client.post(LOGIN, body, format="json", HTTP_X_FORWARDED_FOR="10.0.0.99")
    assert response.status_code == 429
