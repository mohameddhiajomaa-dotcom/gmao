"""Lot 24.1 (E79) : API des formations, des participations, du budget et du plan."""

from datetime import date

import pytest

from apps.people.models import EmployeeSkill, Skill, TargetSkillLevel

pytestmark = pytest.mark.django_db


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


@pytest.fixture
def hr(make_member, site):
    return make_member("hr", site)


@pytest.fixture
def hydraulics(org, trades):
    return Skill.objects.create(
        organisation=org, trade=trades["MEC"], code="HYD", name="Hydraulique"
    )


def test_hr_runs_a_training_and_rule_20_applies(api_client, hr, site, technician, hydraulics):
    created = call(
        api_client,
        hr,
        "post",
        "/api/v1/trainings/",
        {
            "site": str(site.pk),
            "title": "Hydraulique industrielle",
            "provider_name": "CFP Sfax",
            "starts_on": "2026-03-02",
            "duration_hours": "14",
            "cost": "1200",
            "skill": str(hydraulics.pk),
            "target_level": 3,
        },
    )
    assert created.status_code == 201, created.data
    assert created.data["plan_year"] == 2026 and created.data["status"] == "PLANNED"
    url = f"/api/v1/trainings/{created.data['id']}/"
    enrolled = call(
        api_client, hr, "post", url + "participants/", {"employees": [str(technician.pk)]}
    )
    assert enrolled.status_code == 201, enrolled.data
    assert call(api_client, hr, "post", url + "complete/").data["status"] == "DONE"
    pid = enrolled.data[0]["id"]
    validated = call(
        api_client,
        hr,
        "post",
        f"{url}participants/{pid}/validate/",
        {"result": "PASSED", "evaluation": 5},
    )
    assert validated.status_code == 200, validated.data
    assert validated.data["applied"] == "Hydraulique 0 → 3"
    assert EmployeeSkill.objects.get(employee=technician, skill=hydraulics).level == 3
    history = call(
        api_client, hr, "get", f"/api/v1/training-participations/?employee={technician.pk}"
    )
    assert [row["training_title"] for row in history.data["results"]] == [
        "Hydraulique industrielle"
    ]


def test_technician_reads_own_participations_only(
    api_client, hr, site, technician, other_technician, technician_user
):
    created = call(
        api_client,
        hr,
        "post",
        "/api/v1/trainings/",
        {"site": str(site.pk), "title": "SST", "starts_on": "2026-02-10", "duration_hours": "14"},
    ).data
    url = f"/api/v1/trainings/{created['id']}/participants/"
    call(api_client, hr, "post", url, {"employees": [str(technician.pk), str(other_technician.pk)]})
    rows = call(api_client, technician_user, "get", url).data
    assert [row["employee"] for row in rows] == [technician.pk]
    refused = call(
        api_client,
        technician_user,
        "post",
        "/api/v1/trainings/",
        {"site": str(site.pk), "title": "X", "starts_on": "2026-02-10", "duration_hours": "1"},
    )
    assert refused.status_code == 403
    assert call(api_client, technician_user, "post", url, {"employees": []}).status_code == 403


def test_plan_and_budget(api_client, hr, site, technician, tech_title, hydraulics, manager_user):
    TargetSkillLevel.objects.create(job_title=tech_title, skill=hydraulics, target_level=2)
    budget = call(
        api_client,
        hr,
        "post",
        "/api/v1/training-budgets/",
        {"site": str(site.pk), "year": 2026, "amount": "8000"},
    )
    assert budget.status_code == 201, budget.data
    plan = call(api_client, manager_user, "get", f"/api/v1/training-plan/?year=2026&site={site.pk}")
    assert plan.status_code == 200, plan.data
    assert plan.data["budget"] == "8000.000" and plan.data["committed"] == "0.000"
    need = next(row for row in plan.data["needs"] if row["employee"] == str(technician.pk))
    assert (need["skill_name"], need["level"], need["target"], need["covered"]) == (
        "Hydraulique",
        0,
        2,
        False,
    )


def test_storekeeper_has_no_access(api_client, make_member, site):
    keeper = make_member("storekeeper", site)
    assert call(api_client, keeper, "get", "/api/v1/trainings/").status_code == 403
    assert call(api_client, keeper, "get", "/api/v1/training-plan/?year=2026").status_code == 403


def test_dates_are_iso(api_client, hr, site):
    row = call(
        api_client,
        hr,
        "post",
        "/api/v1/trainings/",
        {
            "site": str(site.pk),
            "title": "Lean",
            "starts_on": "2026-05-04",
            "duration_hours": "7",
            "ends_on": "2026-05-03",
        },
    )
    assert row.status_code == 400 and "ends_on" in row.data["errors"]
    assert date(2026, 5, 4)
