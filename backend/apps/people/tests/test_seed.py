import pytest

from apps.core.seed import seed_core
from apps.people.models import ContractType, Department, Employee, EmployeeStatus, Team
from apps.people.seed import seed_people
from apps.people.services.org_chart import org_chart

pytestmark = pytest.mark.django_db

DEMO_STAFF_ACCOUNTS = (
    "responsable@demo.gmao",
    "methodes@demo.gmao",
    "chef.equipe@demo.gmao",
    "technicien@demo.gmao",
    "magasinier@demo.gmao",
)


@pytest.fixture
def org():
    return seed_core("Demo-2026!")  # organisation, sites, comptes et tiers de démonstration


def test_the_people_seed_creates_25_records_once(org):
    seed_people(org)
    summary = seed_people(org)
    assert summary == "25 personnes (4 services, 3 équipes, 2 sous-traitants)"
    staff = Employee.objects.filter(organisation=org)
    assert sorted(staff.values_list("employee_number", flat=True)) == [
        f"M{number:04d}" for number in range(1, 26)
    ]
    externals = staff.filter(contract_type=ContractType.SUBCONTRACTOR)
    assert sorted(externals.values_list("employer_company__name", flat=True)) == [
        "Hydraulique Sfax Services",
        "Électro-Maintenance du Sahel",
    ]
    inactive = staff.filter(status=EmployeeStatus.INACTIVE)
    assert [row.job_title.code for row in inactive] == ["TECH"]
    internal_technicians = staff.filter(job_title__code="TECH").exclude(
        contract_type=ContractType.SUBCONTRACTOR
    )
    assert internal_technicians.count() == 15
    assert staff.filter(job_title__code="CHEF").count() == 3
    assert staff.filter(job_title__code="MAGA").count() == 3
    years = {row.hire_date.year for row in staff}
    assert min(years) == 2008 and max(years) == 2025
    assert staff.filter(trades__is_primary=False).distinct().count() >= 10
    assert Department.objects.get(organisation=org, code="MAG").parent.code == "DT"


def test_the_demo_staff_accounts_are_linked_to_their_record(org):
    seed_people(org)
    for email in DEMO_STAFF_ACCOUNTS:
        record = Employee.objects.get(organisation=org, user__email=email)
        assert record.full_name == record.user.full_name
    assert Employee.objects.filter(organisation=org, user__isnull=False).count() == 5


def test_the_team_leader_heads_the_mechanical_team(org):
    seed_people(org)
    team = Team.objects.get(site__organisation=org, site__code="SFX", code="EQ-MEC")
    assert team.leader.user.email == "chef.equipe@demo.gmao"
    assert team.specialty.code == "MEC"
    assert team.members.filter(user__email="technicien@demo.gmao").exists()
    technician = Employee.objects.get(user__email="technicien@demo.gmao")
    assert technician.manager == team.leader


def test_the_org_chart_starts_with_the_maintenance_manager(org):
    seed_people(org)
    roots = org_chart(Employee.objects.filter(organisation=org))
    assert [root["full_name"] for root in roots] == ["Karim Trabelsi"]
    # Méthodes, 3 chefs d'équipe et la magasinière responsable du magasin.
    assert len(roots[0]["reports"]) == 5
