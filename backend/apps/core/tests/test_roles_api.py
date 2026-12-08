import pytest

from apps.core.models import AuditLogEntry, Role, SiteMembership
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory

pytestmark = pytest.mark.django_db

ROLES = "/api/v1/roles/"
CATALOG = "/api/v1/permissions/"


def system_role(code: str) -> Role:
    return Role.objects.get(code=code, organisation__isnull=True)


def test_the_list_shows_system_roles_and_the_organisation_roles_only(api_client, org, admin):
    Role.objects.create(organisation=org, code="controleur", name="Contrôleur")
    Role.objects.create(organisation=OrganisationFactory(), code="autre", name="Autre")
    api_client.force_authenticate(admin)

    codes = {r["code"] for r in api_client.get(ROLES, {"page_size": 50}).json()["results"]}

    assert {"admin", "technician", "controleur"} <= codes
    assert "autre" not in codes


def test_the_catalog_groups_permissions_by_module_and_model(api_client, admin):
    api_client.force_authenticate(admin)

    catalog = api_client.get(CATALOG).json()

    labels = [module["app_label"] for module in catalog]
    assert labels == sorted(labels)
    assert {"core", "locations"} <= set(labels)
    core = next(module for module in catalog if module["app_label"] == "core")
    site = next(m for m in core["models"] if m["model"] == "site")
    assert {p["code"] for p in site["permissions"]} == {
        "core.view_site",
        "core.add_site",
        "core.change_site",
        "core.delete_site",
    }
    assert {p["action"] for p in site["permissions"]} == {"view", "add", "change", "delete"}


def test_admin_creates_a_custom_role_with_its_permissions(api_client, org, admin):
    api_client.force_authenticate(admin)

    body = {
        "code": "controleur",
        "name": "Contrôleur",
        "permissions": ["core.view_site", "core.view_user"],
    }
    response = api_client.post(ROLES, body, format="json")

    assert response.status_code == 201
    role = Role.objects.get(organisation=org, code="controleur")
    codes = sorted(f"{p.content_type.app_label}.{p.codename}" for p in role.permissions.all())
    assert codes == ["core.view_site", "core.view_user"]


def test_an_unknown_permission_is_rejected(api_client, admin):
    api_client.force_authenticate(admin)
    body = {"code": "x_role", "name": "X", "permissions": ["auth.add_group"]}
    errors = api_client.post(ROLES, body, format="json").json()["errors"]
    assert errors["permissions"] == ["Permission inconnue : auth.add_group."]


def test_a_system_code_is_reserved(api_client, admin):
    api_client.force_authenticate(admin)
    errors = api_client.post(ROLES, {"code": "admin", "name": "Copie"}, format="json").json()[
        "errors"
    ]
    assert errors["code"] == ["Ce code est réservé à un rôle système."]


def test_a_system_role_cannot_be_modified(api_client, admin):
    api_client.force_authenticate(admin)
    url = f"{ROLES}{system_role('technician').id}/"
    assert (
        api_client.patch(url, {"name": "Autre"}, format="json").json()["code"]
        == "system_role_readonly"
    )


def test_duplicating_a_system_role_copies_its_permissions(api_client, org, admin):
    technician = system_role("technician")
    api_client.force_authenticate(admin)

    response = api_client.post(
        f"{ROLES}{technician.id}/duplicate/",
        {"code": "technicien_plus", "name": "Technicien +"},
        format="json",
    )

    assert response.status_code == 201
    copy = Role.objects.get(organisation=org, code="technicien_plus")
    assert not copy.is_system
    assert set(copy.permissions.all()) == set(technician.permissions.all())


def test_a_role_in_use_cannot_be_deleted(api_client, org, admin):
    role = Role.objects.create(organisation=org, code="controleur", name="Contrôleur")
    SiteMembership.objects.create(user=UserFactory(organisation=org), role=role, site=None)
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{ROLES}{role.id}/").json()["code"] == "role_in_use"


def test_permission_changes_are_audited(api_client, org, admin):
    role = Role.objects.create(organisation=org, code="controleur", name="Contrôleur")
    api_client.force_authenticate(admin)

    api_client.patch(f"{ROLES}{role.id}/", {"permissions": ["core.view_site"]}, format="json")

    entry = AuditLogEntry.objects.filter(object_pk=str(role.id), action="UPDATE").latest(
        "timestamp"
    )
    assert entry.changes["permissions"] == [[], ["core.view_site"]]
    assert entry.actor == admin


def test_a_site_limited_admin_cannot_create_a_role(api_client, org, make_member):
    api_client.force_authenticate(make_member("admin", site=SiteFactory(organisation=org)))
    assert api_client.post(ROLES, {"code": "x_role", "name": "X"}, format="json").status_code == 403
