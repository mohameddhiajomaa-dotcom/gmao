import pytest

from apps.core.models import SavedView
from apps.core.tests.factories import OrganisationFactory, UserFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/saved-views/"
BLOCKED = {
    "resource": "companies",
    "name": "Fournisseurs bloqués",
    "filters": {"status": "BLOCKED"},
}


def test_a_user_saves_a_view_and_finds_it_again(api_client, org):
    user = UserFactory(organisation=org)
    api_client.force_authenticate(user)

    assert api_client.post(URL, BLOCKED, format="json").status_code == 201

    views = api_client.get(URL, {"resource": "companies"}).json()["results"]
    assert [(v["name"], v["filters"], v["is_owner"]) for v in views] == [
        ("Fournisseurs bloqués", {"status": "BLOCKED"}, True)
    ]


def test_shared_views_are_visible_to_colleagues_but_not_editable(api_client, org):
    owner, colleague = UserFactory(organisation=org), UserFactory(organisation=org)
    api_client.force_authenticate(owner)
    view_id = api_client.post(URL, {**BLOCKED, "is_shared": True}, format="json").json()["id"]
    api_client.force_authenticate(colleague)

    assert [v["id"] for v in api_client.get(URL, {"resource": "companies"}).json()["results"]] == [
        view_id
    ]
    assert api_client.patch(f"{URL}{view_id}/", {"name": "X"}, format="json").status_code == 403


def test_private_views_and_other_organisations_stay_hidden(api_client, org):
    SavedView.objects.create(
        organisation=org, user=UserFactory(organisation=org), resource="companies", name="Privée"
    )
    other_org = OrganisationFactory()
    SavedView.objects.create(
        organisation=other_org,
        user=UserFactory(organisation=other_org),
        resource="companies",
        name="Ailleurs",
        is_shared=True,
    )
    api_client.force_authenticate(UserFactory(organisation=org))
    assert api_client.get(URL, {"resource": "companies"}).json()["count"] == 0


def test_a_single_default_view_per_resource(api_client, org):
    api_client.force_authenticate(UserFactory(organisation=org))
    api_client.post(URL, {**BLOCKED, "is_default": True}, format="json")
    api_client.post(
        URL,
        {**BLOCKED, "name": "Import", "filters": {"is_import": True}, "is_default": True},
        format="json",
    )

    defaults = [
        v["name"]
        for v in api_client.get(URL, {"resource": "companies"}).json()["results"]
        if v["is_default"]
    ]

    assert defaults == ["Import"]


def test_an_unknown_resource_is_rejected(api_client, org):
    api_client.force_authenticate(UserFactory(organisation=org))
    assert (
        "resource"
        in api_client.post(URL, {**BLOCKED, "resource": "rockets"}, format="json").json()["errors"]
    )
