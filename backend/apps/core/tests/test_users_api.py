import pytest
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.models import Role, SiteMembership, User
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db

USERS = "/api/v1/users/"
MEMBERSHIPS = "/api/v1/site-memberships/"


def system_role(code: str) -> Role:
    return Role.objects.get(code=code, organisation__isnull=True)


def test_admin_creates_a_user_who_receives_an_invitation(
    api_client, admin, mailoutbox, django_capture_on_commit_callbacks
):
    api_client.force_authenticate(admin)

    body = {"email": "Sami@Demo.GMAO", "first_name": "Sami", "last_name": "Feki"}
    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(USERS, body, format="json")

    assert response.status_code == 201
    user = User.objects.get(email="sami@demo.gmao")
    assert user.organisation_id == admin.organisation_id
    assert not user.has_usable_password()
    assert mailoutbox[0].subject == "Activez votre compte GMAO Project"


def test_an_email_already_used_is_rejected_whatever_its_case(api_client, admin):
    UserFactory(email="sami@demo.gmao")
    api_client.force_authenticate(admin)
    body = api_client.post(USERS, {"email": "SAMI@demo.gmao"}, format="json").json()
    assert body["errors"]["email"] == ["Un utilisateur avec cette adresse e-mail existe déjà."]


def test_a_default_site_of_another_organisation_is_rejected(api_client, admin):
    foreign = SiteFactory(organisation=OrganisationFactory())
    api_client.force_authenticate(admin)
    body = {"email": "a@demo.gmao", "default_site": str(foreign.id)}
    assert "default_site" in api_client.post(USERS, body, format="json").json()["errors"]


def test_the_list_only_contains_users_of_the_organisation(api_client, org, admin):
    UserFactory(organisation=org, email="collegue@demo.gmao")
    UserFactory(organisation=OrganisationFactory(), email="ailleurs@autre.tn")
    api_client.force_authenticate(admin)

    emails = {u["email"] for u in api_client.get(USERS).json()["results"]}

    assert "collegue@demo.gmao" in emails
    assert "ailleurs@autre.tn" not in emails


def test_a_site_limited_admin_reads_users_but_cannot_create_one(api_client, org, make_member):
    api_client.force_authenticate(make_member("admin", site=SiteFactory(organisation=org)))
    assert api_client.get(USERS).status_code == 200
    assert api_client.post(USERS, {"email": "x@demo.gmao"}, format="json").status_code == 403


def test_users_are_never_deleted(api_client, org, admin):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{USERS}{user.id}/").status_code == 405


def test_deactivating_a_user_revokes_their_sessions(api_client, org, admin):
    user = UserFactory(organisation=org)
    session = RefreshToken.for_user(user)
    api_client.force_authenticate(admin)

    response = api_client.post(f"{USERS}{user.id}/deactivate/")

    assert response.status_code == 200
    user.refresh_from_db()
    assert not user.is_active
    assert BlacklistedToken.objects.filter(token__jti=session["jti"]).exists()


def test_an_admin_cannot_deactivate_themselves(api_client, admin):
    api_client.force_authenticate(admin)
    body = api_client.post(f"{USERS}{admin.id}/deactivate/").json()
    assert body["code"] == "cannot_deactivate_self"


def test_the_last_organisation_admin_cannot_be_deactivated(api_client, org, admin):
    api_client.force_authenticate(UserFactory(organisation=org, is_superuser=True))
    body = api_client.post(f"{USERS}{admin.id}/deactivate/").json()
    assert body["code"] == "last_admin"


def test_a_deactivated_user_can_be_reactivated(api_client, org, admin):
    user = UserFactory(organisation=org, is_active=False)
    api_client.force_authenticate(admin)
    api_client.post(f"{USERS}{user.id}/reactivate/")
    user.refresh_from_db()
    assert user.is_active


def test_admin_sends_a_reset_link_to_a_user(
    api_client, org, admin, mailoutbox, django_capture_on_commit_callbacks
):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(admin)

    with django_capture_on_commit_callbacks(execute=True):
        response = api_client.post(f"{USERS}{user.id}/send-password-reset/")

    assert response.status_code == 204
    assert mailoutbox[0].to == [user.email]


def test_admin_grants_a_role_on_a_site(api_client, org, admin):
    user, site = UserFactory(organisation=org), SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    body = {"user": str(user.id), "site": str(site.id), "role": str(system_role("technician").id)}
    response = api_client.post(MEMBERSHIPS, body, format="json")

    assert response.status_code == 201
    assert SiteMembership.objects.filter(user=user, site=site, role__code="technician").exists()


def test_a_role_of_another_organisation_cannot_be_granted(api_client, org, admin):
    foreign_role = Role.objects.create(
        organisation=OrganisationFactory(), code="custom", name="Autre"
    )
    api_client.force_authenticate(admin)
    user = UserFactory(organisation=org)
    body = {"user": str(user.id), "site": None, "role": str(foreign_role.id)}
    assert "role" in api_client.post(MEMBERSHIPS, body, format="json").json()["errors"]


def test_the_same_role_cannot_be_granted_twice_on_a_site(api_client, org, admin):
    user, site = UserFactory(organisation=org), SiteFactory(organisation=org)
    grant(user, "technician", site=site)
    api_client.force_authenticate(admin)
    body = {"user": str(user.id), "site": str(site.id), "role": str(system_role("technician").id)}
    errors = api_client.post(MEMBERSHIPS, body, format="json").json()["errors"]
    assert errors["non_field_errors"] == [
        "Ce rôle est déjà attribué à cet utilisateur sur ce site."
    ]


def test_the_last_organisation_admin_role_cannot_be_removed(api_client, admin):
    membership = admin.memberships.get()
    api_client.force_authenticate(admin)
    body = api_client.delete(f"{MEMBERSHIPS}{membership.id}/").json()
    assert body["code"] == "last_admin"
