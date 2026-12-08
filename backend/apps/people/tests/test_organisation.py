import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import SiteFactory
from apps.people.models import Department, JobTitle, Trade
from apps.people.services import organisation as services

pytestmark = pytest.mark.django_db


def department(org, code, name, parent=None, site=None):
    return services.save_department(
        Department(organisation=org, code=code, name=name, parent=parent, site=site)
    )


@pytest.fixture
def technical(org):
    return department(org, "DT", "Direction technique")


def test_a_department_holds_sub_departments(org, technical):
    maintenance = department(org, "MAINT", "Service maintenance", parent=technical)
    assert maintenance.parent == technical


def test_a_department_cannot_go_under_its_own_sub_department(org, technical):
    maintenance = department(org, "MAINT", "Service maintenance", parent=technical)
    technical.parent = maintenance
    with pytest.raises(ValidationError) as error:
        services.save_department(technical)
    assert error.value.message_dict["parent"] == [
        "Un service ne peut pas être placé sous lui-même ou sous l'un de ses sous-services."
    ]


def test_a_department_code_is_unique_in_the_organisation(org, technical):
    with pytest.raises(ValidationError) as error:
        department(org, "dt", "Doublon")
    assert error.value.message_dict["code"] == ["Ce code existe déjà."]


def test_a_department_with_sub_departments_cannot_be_deleted(org, technical):
    department(org, "MAINT", "Service maintenance", parent=technical)
    with pytest.raises(BusinessRuleError) as error:
        services.delete_department(technical)
    assert error.value.code == "has_children"


def test_a_department_site_belongs_to_the_organisation(org):
    foreign = SiteFactory()
    with pytest.raises(ValidationError) as error:
        department(org, "MAINT", "Maintenance", site=foreign)
    assert "site" in error.value.message_dict


def test_a_job_title_proposes_the_technician_category_by_default(org):
    title = services.save_job_title(JobTitle(organisation=org, code="TECH", name="Technicien"))
    assert title.default_category == "TECHNICIAN"


def test_trade_codes_are_unique(org):
    services.save_trade(Trade(organisation=org, code="MEC", name="Mécanique"))
    with pytest.raises(ValidationError):
        services.save_trade(Trade(organisation=org, code="mec", name="Autre"))


def test_hr_on_all_sites_creates_a_trade(api_client, make_member):
    api_client.force_authenticate(make_member("hr"))
    response = api_client.post("/api/v1/trades/", {"code": "ELE", "name": "Électricité"})
    assert response.status_code == 201, response.json()
    assert response.json()["code"] == "ELE"


def test_hr_limited_to_one_site_reads_but_does_not_create(api_client, make_member, org):
    api_client.force_authenticate(make_member("hr", site=SiteFactory(organisation=org)))
    assert api_client.get("/api/v1/trades/").status_code == 200
    response = api_client.post("/api/v1/trades/", {"code": "ELE", "name": "Électricité"})
    assert response.status_code == 403


def test_a_technician_cannot_read_departments(api_client, make_member):
    api_client.force_authenticate(make_member("technician"))
    assert api_client.get("/api/v1/departments/").status_code == 403


def test_the_department_api_and_its_history(api_client, admin, technical):
    api_client.force_authenticate(admin)
    created = api_client.post(
        "/api/v1/departments/",
        {"code": "MAINT", "name": "Service maintenance", "parent": str(technical.id)},
        format="json",
    )
    assert created.status_code == 201, created.json()
    assert created.json()["parent"] == str(technical.id)
    api_client.patch(
        f"/api/v1/departments/{technical.id}/", {"name": "Direction technique et travaux"}
    )
    entries = api_client.get(f"/api/v1/departments/{technical.id}/history/").json()["results"]
    assert entries[0]["action"] == "UPDATE"


def test_a_job_title_with_its_category_through_the_api(api_client, admin):
    api_client.force_authenticate(admin)
    response = api_client.post(
        "/api/v1/job-titles/",
        {"code": "CHEF", "name": "Chef d'équipe", "default_category": "SUPERVISOR"},
        format="json",
    )
    assert response.status_code == 201, response.json()
    assert response.json()["default_category"] == "SUPERVISOR"


def test_a_department_shows_its_head_and_headcount(
    api_client, admin, org, maintenance, make_employee
):
    head = make_employee("M0001", "Karim", "Trabelsi", department=maintenance)
    make_employee("M0002", department=maintenance)
    api_client.force_authenticate(admin)
    response = api_client.patch(
        f"/api/v1/departments/{maintenance.id}/", {"head": str(head.id)}, format="json"
    )
    assert response.status_code == 200, response.json()
    assert (response.json()["head_name"], response.json()["employee_count"]) == (
        "Karim Trabelsi",
        2,
    )
