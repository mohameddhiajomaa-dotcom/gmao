"""Widget d'accueil « Astreinte » (lot 13.2)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.people.services import oncall

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/on_call/"


def test_widget_lists_current_on_call_per_site(
    api_client, technician_user, technician, other_technician, site
):
    today = timezone.localdate()
    oncall.generate(site, employees=[other_technician], start=today - timedelta(days=2), turns=1)
    api_client.force_authenticate(technician_user)
    response = api_client.get(URL)
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["total"] == 1
    item = body["items"][0]
    assert (item["kind"], item["code"], item["title"]) == (
        "on_call_shift",
        site.code,
        "Bilel Haddad",
    )


def test_widget_shows_my_next_turn(api_client, technician_user, technician, site):
    today = timezone.localdate()
    oncall.generate(site, employees=[technician], start=today + timedelta(days=3), turns=1)
    api_client.force_authenticate(technician_user)
    values = {row["key"]: row["value"] for row in api_client.get(URL).json()["values"]}
    assert values["my_next_turn"] == 3


def test_widget_without_turn(api_client, technician_user, technician):
    api_client.force_authenticate(technician_user)
    body = api_client.get(URL).json()
    assert body["total"] == 0
    values = {row["key"]: row["value"] for row in body["values"]}
    assert values["my_next_turn"] is None
