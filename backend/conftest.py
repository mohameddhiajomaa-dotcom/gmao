import pytest
from django.core.cache import cache
from rest_framework.test import APIClient

from apps.core.tests.factories import OrganisationFactory, UserFactory, grant


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


# Fixtures communes à toutes les apps (organisation, administrateur, membre d'un rôle).
@pytest.fixture
def org():
    return OrganisationFactory()


@pytest.fixture
def admin(org):
    user = UserFactory(organisation=org)
    grant(user, "admin")
    return user


@pytest.fixture
def make_member(org):
    def make(role_code: str, site=None):
        user = UserFactory(organisation=org)
        grant(user, role_code, site=site)
        return user

    return make


@pytest.fixture
def run_import(api_client, django_capture_on_commit_callbacks):
    """Envoie un fichier d'import et exécute la tâche (on_commit) dans la foulée."""

    def send(content, resource="suppliers"):
        with django_capture_on_commit_callbacks(execute=True):
            response = api_client.post(
                "/api/v1/imports/", {"resource": resource, "file": content}, format="multipart"
            )
        return response

    return send


@pytest.fixture
def make_custom_member(org):
    """Compte avec un rôle sur mesure, sur tous les sites (audit : droits partiels)."""
    from django.contrib.auth.models import Permission

    from apps.core.models import Role, SiteMembership

    def make(*perms: str, site=None):
        role = Role.objects.create(
            organisation=org, code=f"R{Role.objects.count()}", name="Sur mesure"
        )
        for perm in perms:
            app_label, codename = perm.split(".")
            role.permissions.add(
                Permission.objects.get(content_type__app_label=app_label, codename=codename)
            )
        user = UserFactory(organisation=org)
        SiteMembership.objects.create(user=user, site=site, role=role)
        return user

    return make
