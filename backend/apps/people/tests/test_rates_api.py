import csv
import io
from datetime import date
from decimal import Decimal

import pytest

from apps.people.models import Team
from apps.people.services import rates, teams

pytestmark = pytest.mark.django_db

URL = "/api/v1/labor-rates/"


def payload(trade, **extra):
    return {
        "trade": str(trade.id),
        "category": "TECHNICIAN",
        "hourly_cost": "18.500",
        "valid_from": "2026-01-01",
        **extra,
    }


@pytest.fixture
def add(org, trades):
    def make(cost, day, trade="MEC", category="TECHNICIAN"):
        return rates.add_labor_rate(
            organisation=org,
            trade=trades[trade],
            category=category,
            hourly_cost=Decimal(cost),
            valid_from=day,
        )

    return make


def test_the_maintenance_manager_creates_successive_rates(api_client, make_member, trades):
    api_client.force_authenticate(make_member("maintenance_manager"))
    response = api_client.post(URL, payload(trades["MEC"], valid_from="2020-01-01"), format="json")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["trade_code"], body["hourly_cost"], body["source"], body["is_current"]) == (
        "MEC",
        "18.500",
        "MANUAL",
        True,
    )
    later = api_client.post(URL, payload(trades["MEC"], valid_from="2021-01-01"), format="json")
    assert (later.status_code, later.json()["is_current"]) == (201, True)
    first = api_client.get(f"{URL}{body['id']}/").json()
    assert (first["valid_to"], first["is_current"]) == ("2020-12-31", False)


def test_an_overlapping_rate_is_refused_on_its_date(api_client, admin, trades, add):
    add("18.500", date(2026, 1, 1))
    api_client.force_authenticate(admin)
    response = api_client.post(URL, payload(trades["MEC"], valid_from="2025-06-01"), format="json")
    assert response.status_code == 400
    assert response.json()["errors"] == {"valid_from": ["Une période existe déjà à cette date."]}


def test_hr_and_management_read_without_writing(api_client, make_member, trades, add):
    add("18.500", date(2026, 1, 1))
    for role in ("hr", "management"):
        api_client.force_authenticate(make_member(role))
        assert api_client.get(URL).json()["count"] == 1
        assert api_client.post(URL, payload(trades["ELE"]), format="json").status_code == 403


def test_a_technician_does_not_read_rates(api_client, make_member, site):
    api_client.force_authenticate(make_member("technician", site=site))
    assert api_client.get(URL).status_code == 403


def test_filters_current_on_trade_and_category(api_client, admin, trades, add):
    old = add("17.205", date(2025, 1, 1))
    current = add("18.500", date(2026, 1, 1))
    add("24.000", date(2026, 1, 1), category="SUPERVISOR")
    add("19.500", date(2026, 1, 1), trade="ELE")
    api_client.force_authenticate(admin)

    def ids(**params):
        return {row["id"] for row in api_client.get(URL, params).json()["results"]}

    assert len(ids(current="true")) == 3
    assert ids(trade=str(trades["MEC"].id), category="TECHNICIAN", on="2025-06-15") == {str(old.id)}
    assert ids(trade=str(trades["MEC"].id), category="TECHNICIAN", current="true") == {
        str(current.id)
    }


def test_dates_are_read_only_once_created(api_client, admin, add):
    rate = add("18.500", date(2026, 1, 1))
    api_client.force_authenticate(admin)
    response = api_client.patch(
        f"{URL}{rate.id}/", {"hourly_cost": "18.750", "valid_from": "2026-03-01"}, format="json"
    )
    assert response.status_code == 200, response.json()
    assert (response.json()["hourly_cost"], response.json()["valid_from"]) == (
        "18.750",
        "2026-01-01",
    )


def test_deleting_a_rate_reopens_the_previous_one(api_client, admin, add):
    first = add("17.205", date(2025, 1, 1))
    second = add("18.500", date(2026, 1, 1))
    api_client.force_authenticate(admin)
    assert api_client.delete(f"{URL}{second.id}/").status_code == 204
    assert api_client.get(f"{URL}{first.id}/").json()["valid_to"] is None


def test_the_sheet_shows_the_standard_cost_to_rate_readers_only(
    api_client, make_member, make_employee, site, titles, trades, add
):
    add("18.500", date(2020, 1, 1))  # en vigueur à la date du jour
    chief_account = make_member("team_leader", site=site)
    chief = make_employee("M0010", "Sami", "Gharbi", job_title=titles["CHEF"], user=chief_account)
    team = teams.save_team(Team(site=site, code="EQ-MEC", name="Équipe mécanique", leader=chief))
    technician = make_employee("M0011", trades=[trades["MEC"]], team=team)
    url = f"/api/v1/employees/{technician.id}/"
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert api_client.get(url).json()["standard_cost"] == "18.500"
    api_client.force_authenticate(chief_account)
    assert api_client.get(url).json()["standard_cost"] is None


def test_the_export_lists_the_rates(api_client, admin, add):
    add("18.500", date(2026, 1, 1))
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "csv"})
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0] == [
        "Métier",
        "Catégorie",
        "Coût horaire",
        "Date d'effet",
        "Fin",
        "Source",
        "Référence externe",
    ]
    assert rows[1][:3] == ["MEC", "Technicien", "18.500"]


RATES = "/api/v1/employees/{}/rates/"


def test_the_administrator_manages_individual_rates(api_client, admin, make_employee):
    technician = make_employee("M0001")
    url = RATES.format(technician.id)
    api_client.force_authenticate(admin)
    first = api_client.post(
        url, {"hourly_cost": "21.000", "valid_from": "2020-01-01", "source": "ERP"}, format="json"
    )
    assert first.status_code == 201, first.json()
    second = api_client.post(
        url, {"hourly_cost": "22.000", "valid_from": "2021-01-01"}, format="json"
    )
    assert second.status_code == 201
    second_url = f"{url}{second.json()['id']}/"
    rows = api_client.get(url).json()
    assert [(row["valid_from"], row["valid_to"], row["is_current"]) for row in rows] == [
        ("2021-01-01", None, True),
        ("2020-01-01", "2020-12-31", False),
    ]
    overlap = api_client.post(url, {"hourly_cost": "1", "valid_from": "2020-06-01"}, format="json")
    assert overlap.status_code == 400
    patched = api_client.patch(second_url, {"hourly_cost": "22.500"}, format="json")
    assert patched.json()["hourly_cost"] == "22.500"
    assert api_client.delete(second_url).status_code == 204
    assert api_client.get(url).json()[0]["valid_to"] is None


def test_only_the_administrator_sees_individual_rates(api_client, make_member, make_employee):
    url = RATES.format(make_employee("M0001").id)
    for role in ("maintenance_manager", "hr", "management"):
        api_client.force_authenticate(make_member(role))
        assert api_client.get(url).status_code == 403, role
        body = {"hourly_cost": "21.000", "valid_from": "2026-01-01"}
        assert api_client.post(url, body, format="json").status_code == 403, role


def test_individual_rates_of_an_unknown_sheet_are_not_found(api_client, admin):
    api_client.force_authenticate(admin)
    assert api_client.get(RATES.format("0193a1b2-0000-7000-8000-000000000999")).status_code == 404
