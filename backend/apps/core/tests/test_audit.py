import pytest
from django.contrib.contenttypes.models import ContentType

from apps.core.models import AuditLogEntry, Site
from apps.core.tests.factories import OrganisationFactory, SiteFactory, UserFactory

pytestmark = pytest.mark.django_db

SITES = "/api/v1/sites/"
AUDIT = "/api/v1/audit-log/"


def entries_for(obj):
    return AuditLogEntry.objects.filter(
        content_type=ContentType.objects.get_for_model(obj), object_pk=str(obj.pk)
    )


def test_creating_a_site_records_the_author_and_the_initial_values(api_client, org, admin):
    api_client.force_authenticate(admin)

    body = api_client.post(SITES, {"code": "SFX", "name": "Usine de Sfax"}, format="json").json()

    entry = entries_for(Site.objects.get(pk=body["id"])).get()
    assert entry.action == "CREATE"
    assert entry.actor == admin
    assert entry.organisation_id == org.id
    assert entry.remote_addr == "127.0.0.1"
    assert entry.changes["code"] == [None, "SFX"]
    assert "updated_at" not in entry.changes


def test_updating_a_site_records_only_the_changed_fields(api_client, org, admin):
    site = SiteFactory(organisation=org, name="Ancien nom")
    api_client.force_authenticate(admin)

    api_client.patch(f"{SITES}{site.id}/", {"name": "Nouveau nom"}, format="json")

    assert entries_for(site).get(action="UPDATE").changes == {"name": ["Ancien nom", "Nouveau nom"]}


def test_a_soft_delete_is_recorded_as_a_deletion(api_client, org, admin):
    site = SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    api_client.delete(f"{SITES}{site.id}/")

    entry = entries_for(site).get(action="DELETE")
    assert entry.actor == admin
    assert list(entry.changes) == ["deleted_at"]


def test_saving_an_unchanged_object_records_nothing(org):
    site = SiteFactory(organisation=org)
    site.save()
    assert not entries_for(site).filter(action="UPDATE").exists()


def test_password_hashes_are_never_recorded(org):
    user = UserFactory(organisation=org)
    user.set_password("Nouveau-mot-2026")
    user.save()
    assert all("password" not in entry.changes for entry in entries_for(user))


def test_changes_made_outside_a_request_have_no_author(org):
    site = SiteFactory(organisation=org)
    assert entries_for(site).get(action="CREATE").actor is None


def test_the_audit_log_only_lists_entries_of_the_user_organisation(api_client, org, admin):
    SiteFactory(organisation=org, code="AAA")
    SiteFactory(organisation=OrganisationFactory(), code="XXX")
    api_client.force_authenticate(admin)

    response = api_client.get(AUDIT, {"page_size": 200})
    labels = [e["object_repr"] for e in response.json()["results"]]

    assert any(label.startswith("AAA") for label in labels)
    assert not any(label.startswith("XXX") for label in labels)


def test_the_audit_log_filters_by_target_and_labels_the_fields(api_client, org, admin):
    site = SiteFactory(organisation=org)
    SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    results = api_client.get(AUDIT, {"target": f"core.site:{site.id}"}).json()["results"]

    assert {r["object_pk"] for r in results} == {str(site.id)}
    assert results[0]["target_type"] == "core.site"
    name = next(c for c in results[0]["changes"] if c["field"] == "name")
    assert name["label"] == "nom"
    assert name["old"] is None


def test_the_audit_log_requires_its_view_permission(api_client, org, make_member):
    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.get(AUDIT).status_code == 403


def test_site_history_lists_only_that_site(api_client, org, admin):
    site = SiteFactory(organisation=org)
    SiteFactory(organisation=org)
    api_client.force_authenticate(admin)

    results = api_client.get(f"{SITES}{site.id}/history/").json()["results"]

    assert results
    assert {r["object_pk"] for r in results} == {str(site.id)}
