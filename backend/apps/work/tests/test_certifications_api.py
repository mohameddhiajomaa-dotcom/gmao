"""API des habilitations, de l'aptitude médicale, des exigences d'OT et du forçage (lot 14.2)."""

from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.people.models import Certification, CertificationType, PersonalDataAccessLog
from apps.people.services import certifications

pytestmark = pytest.mark.django_db


@pytest.fixture
def br(org):
    certifications.default_types(org)
    return CertificationType.objects.get(organisation=org, code="BR")


def test_hr_records_a_certification_and_lists_renewals(
    api_client, make_member, site, technician, br
):
    api_client.force_authenticate(make_member("hr", site))
    soon = timezone.localdate() + timedelta(days=20)
    response = api_client.post(
        "/api/v1/certifications/",
        {
            "employee": str(technician.pk),
            "certification_type": str(br.pk),
            "obtained_on": "2024-01-10",
            "expires_on": soon.isoformat(),
            "issuing_body": "APAVE",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    renewals = api_client.get("/api/v1/certifications/renewals/?within=60").json()
    assert [(row["kind"], row["label"], row["employee_name"]) for row in renewals] == [
        ("CERTIFICATION", "BR", "Amine Mansour")
    ]
    listed = api_client.get("/api/v1/certifications/?expiring_within=30").json()
    assert listed["count"] == 1


def test_technician_sees_his_own(api_client, technician_user, technician, other_technician, br):
    for person in (technician, other_technician):
        certifications.save_certification(
            Certification(employee=person, certification_type=br, obtained_on=date(2025, 1, 1))
        )
    api_client.force_authenticate(technician_user)
    rows = api_client.get("/api/v1/certifications/").json()["results"]
    assert [row["employee"] for row in rows] == [str(technician.pk)]
    response = api_client.post(
        "/api/v1/certifications/",
        {
            "employee": str(technician.pk),
            "certification_type": str(br.pk),
            "obtained_on": "2025-01-01",
        },
        format="json",
    )
    assert response.status_code == 403


def test_medical_fitness_restricted_and_logged(
    api_client, make_member, site, technician, team_leader_user
):
    url = f"/api/v1/employees/{technician.pk}/medical-fitness/"
    api_client.force_authenticate(team_leader_user)
    assert api_client.get(url).status_code == 403
    assert not PersonalDataAccessLog.objects.filter(employee=technician).exists()
    api_client.force_authenticate(make_member("hr", site))
    response = api_client.put(url, {"status": "FIT", "valid_until": "2027-06-01"}, format="json")
    assert response.status_code == 200, response.json()
    assert api_client.get(url).json() == {"status": "FIT", "valid_until": "2027-06-01"}
    assert PersonalDataAccessLog.objects.filter(employee=technician).count() == 2


def test_requirements_endpoint(api_client, manager_user, make_wo, br):
    work_order = make_wo()
    api_client.force_authenticate(manager_user)
    url = f"/api/v1/work-orders/{work_order.pk}/requirements/"
    response = api_client.patch(
        url,
        {"certification_types": [str(br.pk)], "skills": [], "machine_qualification": True},
        format="json",
    )
    assert response.status_code == 200, response.json()
    body = api_client.get(url).json()
    assert body["certification_types"] == [str(br.pk)]
    assert body["machine_qualification"] is True


def test_assignment_refused_then_forced_via_api(
    api_client, manager_user, make_wo, technician, trades, br
):
    work_order = make_wo()
    api_client.force_authenticate(manager_user)
    api_client.patch(
        f"/api/v1/work-orders/{work_order.pk}/requirements/",
        {"certification_types": [str(br.pk)], "skills": [], "machine_qualification": False},
        format="json",
    )
    payload = {
        "trade": str(trades["MEC"].pk),
        "employee": str(technician.pk),
        "planned_hours": "4",
        "headcount": 1,
    }
    url = f"/api/v1/work-orders/{work_order.pk}/assignments/"
    refused = api_client.post(url, payload, format="json")
    assert refused.status_code == 400
    assert "BR" in refused.json()["errors"]["employee"][0]
    forced = api_client.post(url, {**payload, "override_reason": "Seul disponible"}, format="json")
    assert forced.status_code == 201, forced.json()
    body = forced.json()
    assert (body["check_result"], body["override_reason"], body["overridden_by_name"]) == (
        "OVERRIDDEN",
        "Seul disponible",
        manager_user.full_name,
    )


def test_control_mode_endpoint(api_client, make_member, site, org):
    url = "/api/v1/certification-types/control/"
    api_client.force_authenticate(make_member("maintenance_manager", site))
    assert api_client.get(url).json() == {"mode": "BLOCK"}
    assert api_client.put(url, {"mode": "WARN"}, format="json").status_code == 403
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert api_client.put(url, {"mode": "WARN"}, format="json").json() == {"mode": "WARN"}
    org.refresh_from_db()
    assert org.settings["certification_control"] == "WARN"
