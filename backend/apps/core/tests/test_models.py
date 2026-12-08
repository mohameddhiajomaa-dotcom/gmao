import pytest
from django.db import IntegrityError, transaction

from apps.core.models import Site, SiteMembership, User
from apps.core.tests.factories import (
    OrganisationFactory,
    RoleFactory,
    SiteFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def test_primary_keys_are_uuid_version_7():
    site = SiteFactory()
    assert site.id.version == 7


def test_uuid7_ids_are_ordered_by_creation():
    first, second = SiteFactory(), SiteFactory()
    assert first.id < second.id


def test_soft_delete_hides_row_from_default_manager_but_keeps_it():
    site = SiteFactory()
    deleter = UserFactory(organisation=site.organisation)

    site.delete(user=deleter)

    assert not Site.objects.filter(pk=site.pk).exists()
    stored = Site.all_objects.get(pk=site.pk)
    assert stored.deleted_at is not None
    assert stored.deleted_by == deleter


def test_restore_brings_a_soft_deleted_row_back():
    site = SiteFactory()
    site.delete()
    site.restore()
    assert Site.objects.filter(pk=site.pk).exists()


def test_site_code_is_unique_within_an_organisation():
    site = SiteFactory(code="SFX")
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteFactory(code="SFX", organisation=site.organisation)


def test_site_code_can_be_reused_after_soft_delete():
    site = SiteFactory(code="SFX")
    site.delete()
    SiteFactory(code="SFX", organisation=site.organisation)


def test_same_site_code_is_allowed_in_another_organisation():
    SiteFactory(code="SFX")
    SiteFactory(code="SFX", organisation=OrganisationFactory())


def test_user_email_is_stored_in_lowercase():
    user = User.objects.create_user(email="Admin@Demo.GMAO", password="x" * 12)
    assert user.email == "admin@demo.gmao"


def test_create_user_requires_an_email():
    with pytest.raises(ValueError, match="obligatoire"):
        User.objects.create_user(email="", password="x" * 12)


def test_full_name_falls_back_to_email():
    user = UserFactory(first_name="", last_name="")
    assert user.full_name == user.email


def test_membership_without_site_is_unique_per_user_and_role():
    user, role = UserFactory(), RoleFactory()
    SiteMembership.objects.create(user=user, site=None, role=role)
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteMembership.objects.create(user=user, site=None, role=role)


def test_the_database_refuses_a_governorate_outside_tunisia():
    with pytest.raises(IntegrityError), transaction.atomic():
        SiteFactory(country="FR", governorate="TN-61")
