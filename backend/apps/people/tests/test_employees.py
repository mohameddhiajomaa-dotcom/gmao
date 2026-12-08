import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.tests.factories import UserFactory
from apps.people.models import Department, Employee, Team
from apps.people.services import employees, teams
from apps.people.services import organisation as organisation_services

pytestmark = pytest.mark.django_db


def test_an_employee_with_two_trades_has_the_first_as_primary(make_employee, trades):
    person = make_employee("M0002", trades=[trades["MEC"], trades["ELE"]])
    rows = {row.trade.code: row.is_primary for row in person.trades.all()}
    assert rows == {"MEC": True, "ELE": False}
    assert person.category == "TECHNICIAN"  # catégorie de la fonction
    assert person.full_name == "Amine Ben Ali"


def test_the_primary_trade_can_be_chosen(make_employee, trades):
    person = make_employee(
        "M0002", trades=[trades["MEC"], trades["ELE"]], primary_trade=trades["ELE"]
    )
    assert person.trades.get(is_primary=True).trade == trades["ELE"]


def test_an_employee_number_is_unique_in_the_organisation(make_employee, other_site):
    make_employee("M0002")
    with pytest.raises(ValidationError) as error:
        make_employee("m0002", site=other_site)
    assert error.value.message_dict["employee_number"] == ["Ce matricule existe déjà."]


def test_nobody_is_their_own_manager_even_through_a_loop(make_employee, manager):
    deputy = make_employee("M0002", manager=manager)
    with pytest.raises(ValidationError) as error:
        employees.update_employee(manager, manager=manager)
    assert error.value.message_dict["manager"] == [
        "Une personne ne peut pas être sous sa propre responsabilité."
    ]
    manager.refresh_from_db()
    with pytest.raises(ValidationError):
        employees.update_employee(manager, manager=deputy)


def test_the_team_is_on_the_site_of_the_employee(make_employee, other_site):
    team = teams.save_team(Team(site=other_site, code="EQ-SOU", name="Équipe Sousse"))
    with pytest.raises(ValidationError) as error:
        make_employee("M0002", team=team)
    assert error.value.message_dict["team"] == ["L'équipe doit être sur le site de rattachement."]


def test_a_subcontractor_belongs_to_a_company_and_an_employee_does_not(make_employee, contractor):
    with pytest.raises(ValidationError) as error:
        make_employee("X0001", contract_type="SUBCONTRACTOR")
    assert error.value.message_dict["employer_company"] == ["Indiquez la société du sous-traitant."]
    with pytest.raises(ValidationError) as error:
        make_employee("M0002", employer_company=contractor)
    assert error.value.message_dict["employer_company"] == [
        "Seul un sous-traitant est rattaché à une société."
    ]
    external = make_employee("X0001", contract_type="SUBCONTRACTOR", employer_company=contractor)
    assert external.is_external


def test_a_user_account_links_to_one_employee_of_its_organisation(org, make_employee):
    account = UserFactory(organisation=org)
    first = make_employee("M0002", user=account)
    with pytest.raises(ValidationError) as error:
        make_employee("M0003", user=account)
    assert error.value.message_dict["user"] == ["Ce compte est déjà lié à une autre fiche."]
    with pytest.raises(ValidationError):
        make_employee("M0004", user=UserFactory())  # autre organisation
    employees.link_user(first, None)
    first.refresh_from_db()
    assert first.user is None
    assert employees.link_user(make_employee("M0003"), account).user == account


def test_an_employee_with_history_is_deactivated_not_deleted(make_employee, manager, org):
    make_employee("M0002", manager=manager)
    with pytest.raises(BusinessRuleError) as error:
        employees.delete_employee(manager)
    assert error.value.code == "has_history"
    assert str(error.value) == "Cette personne a un historique : désactivez-la."
    linked = make_employee("M0003", user=UserFactory(organisation=org))
    with pytest.raises(BusinessRuleError):
        employees.delete_employee(linked)
    mistake = make_employee("M0004")
    employees.delete_employee(mistake)
    assert not Employee.objects.filter(pk=mistake.pk).exists()


def test_a_team_leader_and_a_department_head_have_a_history(make_employee, site, maintenance):
    leader = make_employee("M0002")
    teams.save_team(Team(site=site, code="EQ-MEC", name="Équipe mécanique", leader=leader))
    with pytest.raises(BusinessRuleError):
        employees.delete_employee(leader)
    head = make_employee("M0003")
    maintenance.head = head
    organisation_services.save_department(maintenance)
    with pytest.raises(BusinessRuleError):
        employees.delete_employee(head)


def test_a_registered_history_check_blocks_the_deletion(make_employee):
    person = make_employee("M0002")
    check = lambda employee: "3 OT" if employee.pk == person.pk else None  # noqa: E731
    employees.register_history_check(check)
    try:
        with pytest.raises(BusinessRuleError):
            employees.delete_employee(person)
    finally:
        employees._history_checks.remove(check)


def test_deactivate_then_reactivate(make_employee):
    person = make_employee("M0002")
    employees.deactivate(person)
    person.refresh_from_db()
    assert (person.status, person.status_changed_at is not None) == ("INACTIVE", True)
    with pytest.raises(BusinessRuleError) as error:
        employees.deactivate(person)
    assert error.value.code == "already_inactive"
    assert employees.reactivate(person).status == "ACTIVE"


def test_the_team_leader_is_an_active_employee_of_the_team_site(make_employee, other_site):
    person = make_employee("M0002")
    with pytest.raises(ValidationError) as error:
        teams.save_team(Team(site=other_site, code="EQ-SOU", name="Sousse", leader=person))
    assert "leader" in error.value.message_dict


def test_used_references_cannot_be_deleted(make_employee, titles, maintenance, trades, site):
    make_employee("M0002", department=maintenance, trades=[trades["MEC"]])
    with pytest.raises(BusinessRuleError):
        organisation_services.delete_job_title(titles["TECH"])
    with pytest.raises(BusinessRuleError):
        organisation_services.delete_department(maintenance)
    teams.save_team(Team(site=site, code="EQ-ELE", name="Électricité", specialty=trades["ELE"]))
    with pytest.raises(BusinessRuleError):
        organisation_services.delete_trade(trades["MEC"])
    with pytest.raises(BusinessRuleError):
        organisation_services.delete_trade(trades["ELE"])
    assert Department.objects.filter(pk=maintenance.pk).exists()


def test_audit_44_category_back_to_the_job_title_default(make_employee):
    from apps.people.services import employees as employee_services

    person = make_employee("M0099")
    default = person.job_title.default_category
    other = "SUPERVISOR" if default != "SUPERVISOR" else "TECHNICIAN"
    person = employee_services.update_employee(person, category=other)
    assert person.category == other
    person = employee_services.update_employee(person, category=None)
    assert person.category == default
