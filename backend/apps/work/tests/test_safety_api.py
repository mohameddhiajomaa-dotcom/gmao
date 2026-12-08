"""Lot 23.1 (E78) : API des EPI, accueils sécurité, profils externes et intervenants d'un tiers."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.core.models import Company, LookupValue
from apps.people.models import SafetyInduction
from apps.people.services import safety

pytestmark = pytest.mark.django_db


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


@pytest.fixture
def gloves(org):
    return LookupValue.objects.get(organisation=org, domain="ppe", code="GANTS")


@pytest.fixture
def company(org):
    return Company.objects.create(organisation=org, code="TI-09", name="Hydraulique SA", types=[])


@pytest.fixture
def external(make_employee, company):
    return make_employee(
        "X0001", "Tarek", "Jaziri", contract_type="SUBCONTRACTOR", employer_company=company
    )


def test_hr_issues_and_renews_ppe(api_client, make_member, site, technician, gloves):
    hr = make_member("hr", site)
    created = call(
        api_client,
        hr,
        "post",
        "/api/v1/ppe-issues/",
        {"employee": str(technician.pk), "ppe_type": str(gloves.pk), "size": "9"},
    )
    assert created.status_code == 201, created.data
    assert created.data["ppe_label"] == "Gants de protection" and created.data["is_open"]
    renewed = call(api_client, hr, "post", f"/api/v1/ppe-issues/{created.data['id']}/renew/")
    assert renewed.status_code == 201, renewed.data
    rows = call(api_client, hr, "get", f"/api/v1/ppe-issues/?employee={technician.pk}").data
    assert len(rows["results"]) == 2
    opened = call(api_client, hr, "get", f"/api/v1/ppe-issues/?employee={technician.pk}&open=true")
    assert [row["id"] for row in opened.data["results"]] == [renewed.data["id"]]


def test_technician_reads_own_only(
    api_client, technician_user, technician, other_technician, gloves, admin
):
    for person in (technician, other_technician):
        safety.issue_ppe(person, ppe_type=gloves, actor=admin)
    rows = call(api_client, technician_user, "get", "/api/v1/ppe-issues/").data["results"]
    assert [row["employee"] for row in rows] == [technician.pk]
    refused = call(
        api_client,
        technician_user,
        "post",
        "/api/v1/ppe-issues/",
        {"employee": str(technician.pk), "ppe_type": str(gloves.pk)},
    )
    assert refused.status_code == 403


def test_hse_reads_professional_sheet_not_sensitive(api_client, make_member, site, technician):
    hse = make_member("hse", site)
    assert call(api_client, hse, "get", f"/api/v1/employees/{technician.pk}/").status_code == 200
    fitness = call(api_client, hse, "get", f"/api/v1/employees/{technician.pk}/medical-fitness/")
    assert fitness.status_code == 403


def test_induction_endpoint(api_client, make_member, site, technician):
    hse = make_member("hse", site)
    created = call(
        api_client,
        hse,
        "post",
        "/api/v1/safety-inductions/",
        {"employee": str(technician.pk), "site": str(site.pk), "completed_on": "2026-03-01"},
    )
    assert created.status_code == 201, created.data
    assert created.data["valid_until"] == "2027-03-01"


def test_external_profile_endpoint(api_client, make_member, site, external, technician):
    hr = make_member("hr", site)
    url = f"/api/v1/employees/{external.pk}/external-profile/"
    assert call(api_client, hr, "get", url).data["access_badge"] == ""
    saved = call(
        api_client,
        hr,
        "put",
        url,
        {"prevention_plan_ref": "PP-014", "access_badge": "B-12", "intervention_end": "2026-12-31"},
    )
    assert saved.status_code == 200, saved.data
    assert saved.data["access_badge"] == "B-12"
    internal = f"/api/v1/employees/{technician.pk}/external-profile/"
    assert call(api_client, hr, "put", internal, {"access_badge": "X"}).status_code == 400


def test_company_external_workers(api_client, make_member, site, external, company, admin):
    safety.save_induction(
        SafetyInduction(
            employee=external,
            site=site,
            completed_on=timezone.localdate() - timedelta(days=10),
        ),
        actor=admin,
    )
    rows = call(
        api_client,
        make_member("hr", site),
        "get",
        f"/api/v1/external-workers/?company={company.pk}",
    ).data
    assert [row["employee_name"] for row in rows] == ["Tarek Jaziri"]
    assert rows[0]["induction_valid"] is True


def test_renewals_include_inductions_and_export(api_client, make_member, site, technician, admin):
    safety.save_induction(
        SafetyInduction(
            employee=technician,
            site=site,
            completed_on=timezone.localdate() - timedelta(days=350),
            valid_until=timezone.localdate() + timedelta(days=15),
        ),
        actor=admin,
    )
    hr = make_member("hr", site)
    rows = call(api_client, hr, "get", "/api/v1/certifications/renewals/?within=60").data
    assert [row["kind"] for row in rows] == ["INDUCTION"]
    export = call(api_client, hr, "get", "/api/v1/certifications/renewals/?within=60&export=xlsx")
    assert export.status_code == 200 and export.content[:2] == b"PK"
