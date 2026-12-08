import csv
import io

import pytest

from apps.people.models import Team
from apps.people.services import teams

pytestmark = pytest.mark.django_db

URL = "/api/v1/employees/"


@pytest.fixture
def staff(site, other_site, make_employee, make_member, manager, titles):
    """Une équipe mécanique à SFX (chef + 2 techniciens), un technicien à SOU."""
    chief_account = make_member("team_leader", site=site)
    tech_account = make_member("technician", site=site)
    chief = make_employee("M0010", "Sami", "Gharbi", job_title=titles["CHEF"], user=chief_account)
    team = teams.save_team(Team(site=site, code="EQ-MEC", name="Équipe mécanique", leader=chief))
    member = make_employee("M0011", "Amine", "Ben Ali", team=team, user=tech_account)
    other = make_employee("M0012", "Yassine", "Jaziri", team=team)
    outsider = make_employee("M0013", "Nizar", "Hamdi")
    sousse = make_employee("M0020", "Rania", "Mansouri", site=other_site)
    return {
        "chief": chief,
        "chief_account": chief_account,
        "member": member,
        "tech_account": tech_account,
        "other": other,
        "outsider": outsider,
        "sousse": sousse,
        "team": team,
    }


def codes(response):
    return sorted(row["employee_number"] for row in response.json()["results"])


def test_hr_on_all_sites_creates_an_employee_with_trades(
    api_client, make_member, site, trades, titles
):
    api_client.force_authenticate(make_member("hr"))
    payload = {
        "site": str(site.id),
        "employee_number": "M0100",
        "first_name": "Ines",
        "last_name": "Chaabane",
        "job_title": str(titles["TECH"].id),
        "trade_ids": [str(trades["MEC"].id), str(trades["ELE"].id)],
        "primary_trade": str(trades["ELE"].id),
    }
    response = api_client.post(URL, payload, format="json")
    assert response.status_code == 201, response.json()
    body = response.json()
    assert (body["full_name"], body["category"], body["job_title_name"]) == (
        "Ines Chaabane",
        "TECHNICIAN",
        "Technicien",
    )
    assert [(t["trade_code"], t["is_primary"]) for t in body["trades"]] == [
        ("ELE", True),
        ("MEC", False),
    ]


def test_a_manager_limited_to_sfx_does_not_see_sousse(api_client, make_member, site, staff):
    api_client.force_authenticate(make_member("maintenance_manager", site=site))
    assert "M0020" not in codes(api_client.get(URL))
    assert api_client.get(f"{URL}{staff['sousse'].id}/").status_code == 404


def test_a_team_leader_sees_their_team_and_their_own_sheet(api_client, staff):
    api_client.force_authenticate(staff["chief_account"])
    assert codes(api_client.get(URL)) == ["M0010", "M0011", "M0012"]
    assert api_client.get(f"{URL}{staff['outsider'].id}/").status_code == 404


def test_a_technician_only_sees_their_own_sheet(api_client, staff):
    api_client.force_authenticate(staff["tech_account"])
    assert codes(api_client.get(URL)) == ["M0011"]
    response = api_client.patch(f"{URL}{staff['member'].id}/", {"work_phone": "1"}, format="json")
    assert response.status_code == 403


def test_a_storekeeper_sees_no_sheet(api_client, make_member, staff):
    api_client.force_authenticate(make_member("storekeeper"))
    assert api_client.get(URL).status_code == 403


def test_deactivated_people_leave_the_active_list(api_client, admin, staff):
    api_client.force_authenticate(admin)
    response = api_client.post(f"{URL}{staff['outsider'].id}/deactivate/")
    assert (response.status_code, response.json()["status"]) == (200, "INACTIVE")
    assert "M0013" not in codes(api_client.get(URL, {"status": "ACTIVE"}))
    assert api_client.post(f"{URL}{staff['outsider'].id}/reactivate/").json()["status"] == "ACTIVE"


def test_linking_a_user_account(api_client, admin, org, staff):
    from apps.core.tests.factories import UserFactory

    account = UserFactory(organisation=org)
    api_client.force_authenticate(admin)
    url = f"{URL}{staff['outsider'].id}/link-user/"
    response = api_client.post(url, {"user": str(account.id)}, format="json")
    assert (response.status_code, response.json()["user_email"]) == (200, account.email)
    other = api_client.post(
        f"{URL}{staff['other'].id}/link-user/", {"user": str(account.id)}, format="json"
    )
    assert other.status_code == 400
    assert api_client.post(url, {"user": None}, format="json").json()["user"] is None


def test_me_returns_the_sheet_of_the_connected_user(api_client, make_member, staff):
    api_client.force_authenticate(staff["tech_account"])
    assert api_client.get(f"{URL}me/").json()["employee_number"] == "M0011"
    api_client.force_authenticate(make_member("buyer"))
    assert api_client.get(f"{URL}me/").status_code == 404


def test_me_respects_the_role_matrix(api_client, make_member, make_employee, site, staff):
    """Magasinier : aucun accès aux fiches du personnel (SPEC, matrice des rôles), pas même la
    sienne par `me`."""
    account = make_member("storekeeper", site=site)
    make_employee("M0030", "Rim", "Ayari", user=account)
    api_client.force_authenticate(account)
    assert api_client.get(f"{URL}me/").status_code == 404


def test_the_external_filter(api_client, admin, make_employee, contractor, staff):
    make_employee(
        "X0001", "Walid", "Sassi", contract_type="SUBCONTRACTOR", employer_company=contractor
    )
    api_client.force_authenticate(admin)
    response = api_client.get(URL, {"external": "true"})
    assert codes(response) == ["X0001"]
    assert response.json()["results"][0]["employer_company_name"] == "Hydraulique Sfax Services"


def test_the_export_lists_the_staff(api_client, admin, staff):
    api_client.force_authenticate(admin)
    response = api_client.get(f"{URL}export/", {"file_format": "csv"})
    rows = list(csv.reader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
    assert rows[0][:4] == ["Matricule", "Nom", "Prénom", "Site"]


def test_the_global_search_finds_people_without_accents(api_client, admin, staff):
    api_client.force_authenticate(admin)
    results = api_client.get("/api/v1/search/", {"q": "ben ali", "types": "employees"}).json()
    assert [row["link"] for row in results] == [f"/employees/{staff['member'].id}"]


def test_documents_attach_to_an_employee(api_client, admin, staff):
    api_client.force_authenticate(admin)
    target = f"people.employee:{staff['member'].id}"
    assert api_client.get("/api/v1/documents/", {"target": target}).status_code == 200


def test_teams_count_their_members_and_keep_their_leader_on_site(
    api_client, admin, staff, other_site
):
    api_client.force_authenticate(admin)
    rows = api_client.get("/api/v1/teams/").json()["results"]
    assert [(row["code"], row["member_count"], row["leader_name"]) for row in rows] == [
        ("EQ-MEC", 2, "Sami Gharbi")
    ]
    payload = {
        "site": str(other_site.id),
        "code": "EQ-SOU",
        "name": "Sousse",
        "leader": str(staff["chief"].id),
    }
    assert api_client.post("/api/v1/teams/", payload, format="json").status_code == 400


def test_employee_changes_are_in_the_history(api_client, admin, staff):
    api_client.force_authenticate(admin)
    api_client.patch(
        f"{URL}{staff['member'].id}/", {"work_phone": "+216 74 000 111"}, format="json"
    )
    entries = api_client.get(f"{URL}{staff['member'].id}/history/").json()["results"]
    assert entries[0]["action"] == "UPDATE"


def test_employees_can_be_saved_as_a_view(api_client, admin):
    api_client.force_authenticate(admin)
    payload = {"resource": "employees", "name": "Externes", "filters": {"external": True}}
    assert api_client.post("/api/v1/saved-views/", payload, format="json").status_code == 201
