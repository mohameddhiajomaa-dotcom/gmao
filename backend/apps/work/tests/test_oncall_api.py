"""API des astreintes et message de la règle 16 (lot 13.2)."""

from datetime import date, datetime, timedelta
from unittest import mock
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.people.services import oncall

pytestmark = pytest.mark.django_db

TUNIS = ZoneInfo("Africa/Tunis")
URL = "/api/v1/on-call-shifts/"


@pytest.fixture
def crew(make_employee, team):
    return [
        make_employee("M0011", "Rania", "Ferchichi", team=team, work_phone="+216 74 411 177"),
        make_employee("M0012", "Ahmed", "Kammoun", team=team, work_phone="+216 74 412 184"),
    ]


def test_manager_generates_a_rotation(api_client, make_member, site, crew):
    api_client.force_authenticate(make_member("maintenance_manager", site))
    response = api_client.post(
        f"{URL}generate/",
        {
            "site": str(site.pk),
            "employees": [str(crew[1].pk), str(crew[0].pk)],
            "start": "2026-11-02",
            "days": 7,
            "turns": 3,
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert [row["employee_name"] for row in response.json()] == [
        "Ahmed Kammoun",
        "Rania Ferchichi",
        "Ahmed Kammoun",
    ]
    assert response.json()[0]["phone"] == "+216 74 412 184"
    listed = api_client.get(f"{URL}?site={site.pk}").json()
    assert listed["count"] == 3


def test_technician_reads_current_but_cannot_write(api_client, make_member, site, crew):
    today = timezone.localdate()
    oncall.generate(site, employees=crew, start=today - timedelta(days=3), turns=2)
    api_client.force_authenticate(make_member("technician", site))
    response = api_client.get(f"{URL}current/?site={site.pk}")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body[0]["site_code"] == site.code
    assert body[0]["shift"]["employee_name"] in {"Rania Ferchichi", "Ahmed Kammoun"}
    response = api_client.post(
        f"{URL}generate/",
        {"site": str(site.pk), "employees": [str(crew[0].pk)], "start": "2027-01-04", "turns": 1},
        format="json",
    )
    assert response.status_code == 403


def test_other_site_hidden(api_client, make_member, site, other_site, crew):
    shifts = oncall.generate(site, employees=crew, start=date(2026, 11, 2), turns=1)
    api_client.force_authenticate(make_member("maintenance_manager", other_site))
    assert api_client.get(f"{URL}{shifts[0].pk}/").status_code == 404
    response = api_client.get(f"{URL}current/?site={site.pk}")
    assert response.status_code == 404


def test_urgent_request_returns_the_notice(api_client, requester, machine, site, crew):
    oncall.generate(site, employees=crew, start=date(2026, 11, 9), turns=1)
    api_client.force_authenticate(requester)
    sunday = datetime(2026, 11, 15, 10, tzinfo=TUNIS)
    with mock.patch("apps.work.services.requests.timezone.now", return_value=sunday):
        response = api_client.post(
            "/api/v1/work-requests/",
            {"asset": str(machine.pk), "title": "Fuite", "urgency": "URGENT"},
            format="json",
        )
    assert response.status_code == 201, response.json()
    assert response.json()["on_call_notice"] == {
        "mode": "ON_CALL",
        "name": "Rania Ferchichi",
        "phone": "+216 74 411 177",
    }


def test_schedule_lists_on_call_turns(api_client, manager_user, site, crew):
    oncall.generate(site, employees=crew, start=date(2026, 11, 2), turns=2)
    api_client.force_authenticate(manager_user)
    response = api_client.get(
        f"/api/v1/employees/{crew[1].pk}/schedule/?from=2026-11-01&to=2026-11-30"
    )
    assert response.status_code == 200, response.json()
    turns = response.json()["on_call"]
    assert len(turns) == 1
    assert turns[0]["starts_at"].startswith("2026-11-09T08:00")
