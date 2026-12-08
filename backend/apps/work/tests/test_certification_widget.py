"""Widget d'accueil « Habilitations à renouveler » (lot 14.2)."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.people.models import Certification, CertificationType
from apps.people.services import certifications

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/expiring_certifications/"


@pytest.fixture
def expiring(org, technician, other_technician):
    certifications.default_types(org)
    br = CertificationType.objects.get(organisation=org, code="BR")
    today = timezone.localdate()
    for person, days in ((technician, 20), (other_technician, -3)):
        Certification.objects.create(
            employee=person,
            certification_type=br,
            obtained_on=date(2023, 1, 1),
            expires_on=today + timedelta(days=days),
        )
    return br


def codes(body):
    return [(row["kind"], row["code"], row["title"], row["overdue"]) for row in body["items"]]


def test_technician_sees_his_own(api_client, technician_user, expiring):
    api_client.force_authenticate(technician_user)
    body = api_client.get(URL).json()
    assert codes(body) == [("certification", "BR", "Amine Mansour", False)]


def test_team_leader_sees_his_team(api_client, team_leader_user, expiring):
    api_client.force_authenticate(team_leader_user)
    assert [row["title"] for row in api_client.get(URL).json()["items"]] == ["Amine Mansour"]


def test_hr_sees_the_site_expired_first(api_client, make_member, site, expiring):
    api_client.force_authenticate(make_member("hr", site))
    body = api_client.get(URL).json()
    assert codes(body) == [
        ("certification", "BR", "Bilel Haddad", True),
        ("certification", "BR", "Amine Mansour", False),
    ]
    values = {row["key"]: row["value"] for row in body["values"]}
    assert values == {"expired": 1, "within_30": 1}


def test_requester_has_no_widget(api_client, requester):
    api_client.force_authenticate(requester)
    assert api_client.get(URL).status_code in (403, 404)
