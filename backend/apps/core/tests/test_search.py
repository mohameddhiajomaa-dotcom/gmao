import pytest

from apps.core.models import Company
from apps.core.tests.factories import OrganisationFactory, SiteFactory

pytestmark = pytest.mark.django_db

URL = "/api/v1/search/"


@pytest.fixture
def companies(org):
    for code, name in (
        ("TI-00001", "Schuler Pressen GmbH"),
        ("TI-00002", "Électro-Maintenance du Sahel"),
    ):
        Company.objects.create(organisation=org, code=code, name=name, types=["REPAIRER"])


def labels(api_client, q, **params):
    return [r["label"] for r in api_client.get(URL, {"q": q, **params}).json()]


def test_search_ignores_accents_and_case(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert labels(api_client, "electro") == ["Électro-Maintenance du Sahel"]


def test_search_tolerates_a_typo(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert "Schuler Pressen GmbH" in labels(api_client, "Shuler Presen")


def test_search_finds_a_code(api_client, admin, companies):
    api_client.force_authenticate(admin)
    results = api_client.get(URL, {"q": "TI-00002"}).json()
    assert (results[0]["type"], results[0]["link"]) == (
        "companies",
        f"/companies/{Company.objects.get(code='TI-00002').id}",
    )


def test_search_never_returns_what_the_user_cannot_read(api_client, org, companies, make_member):
    SiteFactory(organisation=org, code="SFX", name="Usine de Sfax")
    sou = SiteFactory(organisation=org, code="SOU", name="Usine de Sousse")
    Company.objects.create(
        organisation=OrganisationFactory(), code="Z", name="Schuler Ailleurs", types=["CARRIER"]
    )
    api_client.force_authenticate(make_member("technician", site=sou))

    results = (
        api_client.get(URL, {"q": "usine"}).json() + api_client.get(URL, {"q": "schuler"}).json()
    )

    assert [(r["type"], r["label"]) for r in results] == [("sites", "Usine de Sousse")]


def test_a_too_short_query_returns_nothing(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert api_client.get(URL, {"q": "s"}).json() == []


def test_types_restrict_the_search(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert {
        r["type"] for r in api_client.get(URL, {"q": "schuler", "types": "users"}).json()
    } == set()


def test_search_tolerates_a_typo_in_a_single_word(api_client, admin, companies):
    api_client.force_authenticate(admin)
    assert "Schuler Pressen GmbH" in labels(api_client, "shuler")
