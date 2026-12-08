import pytest

from apps.core.models import Comment, Company
from apps.core.tests.factories import OrganisationFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/comments/"


@pytest.fixture
def target(org):
    company = Company.objects.create(
        organisation=org, code="TI-00001", name="Schuler", types=["MACHINE_BUILDER"]
    )
    return f"core.company:{company.id}"


def test_a_reader_comments_an_object_and_sees_the_thread(api_client, target, make_member):
    storekeeper = make_member("storekeeper")
    api_client.force_authenticate(storekeeper)

    created = api_client.post(
        URL, {"target": target, "body": "Délai confirmé par téléphone."}, format="json"
    )

    assert created.status_code == 201
    thread = api_client.get(URL, {"target": target}).json()["results"]
    assert [(c["body"], c["author"]["id"], c["can_delete"]) for c in thread] == [
        ("Délai confirmé par téléphone.", str(storekeeper.id), True)
    ]


def test_an_empty_comment_is_refused(api_client, target, admin):
    api_client.force_authenticate(admin)
    errors = api_client.post(URL, {"target": target, "body": "  "}, format="json").json()["errors"]
    assert "body" in errors


def test_only_the_author_deletes_a_comment(api_client, target, admin, make_member):
    api_client.force_authenticate(make_member("buyer"))
    comment_id = api_client.post(
        URL, {"target": target, "body": "À relancer."}, format="json"
    ).json()["id"]
    api_client.force_authenticate(admin)

    assert api_client.get(URL, {"target": target}).json()["results"][0]["can_delete"] is False
    assert api_client.delete(f"{URL}{comment_id}/").status_code == 403
    assert Comment.objects.filter(pk=comment_id).exists()


def test_comments_of_an_invisible_object_are_hidden(api_client, admin):
    foreign = Company.objects.create(
        organisation=OrganisationFactory(), code="X", name="X", types=["CARRIER"]
    )
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"target": f"core.company:{foreign.id}"}).status_code == 404


def test_a_user_without_access_to_the_object_cannot_comment(api_client, target, make_member, org):
    from apps.core.tests.factories import SiteFactory

    api_client.force_authenticate(make_member("technician", site=SiteFactory(organisation=org)))
    assert api_client.post(URL, {"target": target, "body": "?"}, format="json").status_code == 404
