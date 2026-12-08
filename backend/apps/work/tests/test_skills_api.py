"""API des compétences, de la matrice et de la formation machine (lot 14.1)."""

import pytest

from apps.people.models import Skill
from apps.people.services import skills

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalogue(org, trades):
    return {
        code: skills.save_skill(
            Skill(organisation=org, trade=trades["MEC"], code=code, name=name, is_critical=critical)
        )
        for code, name, critical in (("HYD", "Hydraulique", False), ("SOU", "Soudure TIG", True))
    }


def test_manager_rates_and_reads_the_matrix(api_client, manager_user, technician, catalogue):
    api_client.force_authenticate(manager_user)
    response = api_client.put(
        "/api/v1/employee-skills/set/",
        {"employee": str(technician.pk), "skill": str(catalogue["HYD"].pk), "level": 3},
        format="json",
    )
    assert response.status_code == 200, response.json()
    assert response.json()["level"] == 3
    matrix = api_client.get("/api/v1/skills/matrix/").json()
    row = next(row for row in matrix["rows"] if row["employee"]["id"] == str(technician.pk))
    assert row["cells"][0]["level"] == 3
    cleared = api_client.put(
        "/api/v1/employee-skills/set/",
        {"employee": str(technician.pk), "skill": str(catalogue["HYD"].pk), "level": None},
        format="json",
    )
    assert cleared.status_code == 204


def test_team_leader_sees_his_team_matrix_only(
    api_client, team_leader_user, technician, other_technician, catalogue
):
    api_client.force_authenticate(team_leader_user)
    rows = api_client.get("/api/v1/skills/matrix/").json()["rows"]
    ids = {row["employee"]["id"] for row in rows}
    assert str(technician.pk) in ids
    assert str(other_technician.pk) not in ids
    response = api_client.put(
        "/api/v1/employee-skills/set/",
        {"employee": str(other_technician.pk), "skill": str(catalogue["HYD"].pk), "level": 2},
        format="json",
    )
    assert response.status_code in (400, 403)


def test_requester_has_no_access(api_client, requester):
    api_client.force_authenticate(requester)
    assert api_client.get("/api/v1/skills/matrix/").status_code == 403


def test_single_holder_endpoint(api_client, manager_user, technician, catalogue):
    skills.set_level(technician, catalogue["SOU"], 4)
    api_client.force_authenticate(manager_user)
    rows = api_client.get("/api/v1/skills/single-holder/").json()
    assert [(row["skill"]["code"], [h["full_name"] for h in row["holders"]]) for row in rows] == [
        ("SOU", ["Amine Mansour"])
    ]


def test_qualification_crud_and_machine_list(api_client, manager_user, technician, machine):
    api_client.force_authenticate(manager_user)
    response = api_client.post(
        "/api/v1/machine-qualifications/",
        {
            "employee": str(technician.pk),
            "asset": str(machine.pk),
            "level": "AUTHORIZED",
            "trained_on": "2026-03-02",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    listed = api_client.get(f"/api/v1/assets/{machine.pk}/qualifications/").json()
    assert [(row["employee_name"], row["level"]) for row in listed] == [
        ("Amine Mansour", "AUTHORIZED")
    ]
    mine = api_client.get(f"/api/v1/machine-qualifications/?employee={technician.pk}").json()
    assert mine["count"] == 1


def test_reference_needs_all_sites_or_hr(api_client, make_member, site):
    api_client.force_authenticate(make_member("maintenance_manager", site))
    payload = {"code": "PNE", "name": "Pneumatique", "is_critical": False}
    assert api_client.post("/api/v1/skills/", payload, format="json").status_code == 403
    api_client.force_authenticate(make_member("hr"))
    assert api_client.post("/api/v1/skills/", payload, format="json").status_code == 201
