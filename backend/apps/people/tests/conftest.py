import pytest

from apps.core.models import Company
from apps.core.tests.factories import SiteFactory
from apps.people.models import Department, JobTitle, Trade
from apps.people.services import employees
from apps.people.services import organisation as organisation_services


@pytest.fixture
def site(org):
    return SiteFactory(organisation=org, code="SFX")


@pytest.fixture
def other_site(org):
    return SiteFactory(organisation=org, code="SOU")


@pytest.fixture
def maintenance(org):
    return organisation_services.save_department(
        Department(organisation=org, code="MAINT", name="Service maintenance")
    )


@pytest.fixture
def titles(org):
    def make(code, name, category):
        return organisation_services.save_job_title(
            JobTitle(organisation=org, code=code, name=name, default_category=category)
        )

    return {
        "RESP": make("RESP", "Responsable maintenance", "EXECUTIVE"),
        "CHEF": make("CHEF", "Chef d'équipe", "SUPERVISOR"),
        "TECH": make("TECH", "Technicien", "TECHNICIAN"),
    }


@pytest.fixture
def trades(org):
    def make(code, name):
        return organisation_services.save_trade(Trade(organisation=org, code=code, name=name))

    return {"MEC": make("MEC", "Mécanique"), "ELE": make("ELE", "Électricité")}


@pytest.fixture
def contractor(org):
    return Company.objects.create(
        organisation=org, code="TI-00009", name="Hydraulique Sfax Services", types=[]
    )


@pytest.fixture
def make_employee(site, titles):
    def make(number, first_name="Amine", last_name="Ben Ali", **fields):
        fields.setdefault("job_title", titles["TECH"])
        fields.setdefault("site", site)
        return employees.create_employee(
            employee_number=number, first_name=first_name, last_name=last_name, **fields
        )

    return make


@pytest.fixture
def manager(make_employee, titles):
    return make_employee("M0001", "Karim", "Trabelsi", job_title=titles["RESP"])
