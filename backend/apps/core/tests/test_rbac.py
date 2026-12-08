import pytest

from apps.core.models import Role
from apps.core.rbac import (
    has_perm_somewhere,
    has_site_perm,
    permissions_by_site,
    site_access,
    sync_system_roles,
)
from apps.core.tests.factories import SiteFactory, UserFactory, grant

pytestmark = pytest.mark.django_db

EXPECTED_ROLES = {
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


def test_the_eleven_system_roles_exist_after_migrations():
    codes = set(Role.objects.filter(organisation__isnull=True).values_list("code", flat=True))
    assert codes == EXPECTED_ROLES


def test_sync_system_roles_is_idempotent():
    sync_system_roles()
    sync_system_roles()
    assert Role.objects.filter(organisation__isnull=True).count() == 11


def test_admin_role_has_every_core_permission():
    admin = Role.objects.get(code="admin")
    codenames = set(admin.permissions.values_list("codename", flat=True))
    assert {"add_site", "change_site", "delete_site", "view_site", "add_user"} <= codenames


def test_management_role_is_read_only():
    management = Role.objects.get(code="management")
    codenames = list(management.permissions.values_list("codename", flat=True))
    assert codenames
    assert all(codename.startswith("view_") for codename in codenames)


def test_membership_on_one_site_gives_access_to_that_site_only():
    site_a = SiteFactory()
    site_b = SiteFactory(organisation=site_a.organisation)
    user = UserFactory(organisation=site_a.organisation)
    grant(user, "technician", site=site_a)

    assert has_site_perm(user, "core.view_site", site_a.id)
    assert not has_site_perm(user, "core.view_site", site_b.id)
    assert not has_site_perm(user, "core.add_site", site_a.id)


def test_membership_without_site_covers_all_sites():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "admin", site=None)

    access = site_access(user, "core.change_site")
    assert access.all_sites
    assert access.allows(site.id)


def test_user_without_membership_has_no_access():
    user = UserFactory()
    assert site_access(user, "core.view_site").is_empty
    assert not has_perm_somewhere(user, "core.view_site")


def test_inactive_user_has_no_access():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation, is_active=False)
    grant(user, "admin")
    assert site_access(user, "core.view_site").is_empty


def test_superuser_has_full_access():
    user = UserFactory(is_superuser=True)
    assert site_access(user, "core.delete_site").all_sites


def test_membership_on_a_deleted_site_gives_no_access():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    site.delete()
    assert not has_perm_somewhere(user, "core.view_site")


def test_permissions_by_site_groups_permissions_per_site():
    site = SiteFactory()
    user = UserFactory(organisation=site.organisation)
    grant(user, "technician", site=site)
    grant(user, "management", site=None)

    result = permissions_by_site(user)

    assert "core.view_site" in result[str(site.id)]
    assert "core.view_user" in result["*"]
