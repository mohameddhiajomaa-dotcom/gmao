"""Matrice de polyvalence, écarts au niveau cible, compétences critiques à détenteur unique."""

import pytest

from apps.people.models import Employee, Skill
from apps.people.selectors import skills as selectors
from apps.people.services import employees, skills

pytestmark = pytest.mark.django_db


@pytest.fixture
def catalogue(org, trades):
    return {
        code: skills.save_skill(
            Skill(organisation=org, trade=trades["MEC"], code=code, name=name, is_critical=critical)
        )
        for code, name, critical in (
            ("HYD", "Hydraulique", False),
            ("SOU", "Soudure TIG", True),
            ("VAR", "Variateurs", True),
        )
    }


def test_matrix_cells_and_targets(technician, leader, catalogue, tech_title):
    skills.set_level(technician, catalogue["HYD"], 2)
    skills.save_target(tech_title, catalogue["HYD"], 3)
    result = selectors.matrix(
        Employee.objects.filter(pk__in=[technician.pk, leader.pk]),
        Skill.objects.filter(pk__in=[skill.pk for skill in catalogue.values()]),
    )
    assert [skill["code"] for skill in result["skills"]] == ["HYD", "SOU", "VAR"]
    row = next(row for row in result["rows"] if row["employee"]["id"] == technician.pk)
    assert row["cells"][0] == {"skill": catalogue["HYD"].pk, "level": 2, "target": 3}
    assert row["cells"][1] == {"skill": catalogue["SOU"].pk, "level": None, "target": None}


def test_matrix_query_count(make_employee, catalogue, django_assert_max_num_queries):
    people = [make_employee(f"Q{index:04d}", "Prénom", f"Nom {index}") for index in range(10)]
    for person in people:
        skills.set_level(person, catalogue["HYD"], 3)
    with django_assert_max_num_queries(6):
        result = selectors.matrix(
            Employee.objects.filter(pk__in=[person.pk for person in people]),
            Skill.objects.all(),
        )
    assert len(result["rows"]) == 10


def test_gaps_sorted_by_size(technician, leader, catalogue, tech_title):
    skills.save_target(tech_title, catalogue["HYD"], 4)
    skills.save_target(tech_title, catalogue["SOU"], 3)
    skills.set_level(technician, catalogue["HYD"], 3)
    rows = selectors.gaps(Employee.objects.filter(pk=technician.pk), Skill.objects.all())
    assert [(row["skill"].code, row["gap"]) for row in rows] == [("SOU", 3), ("HYD", 1)]


def test_function_without_target_has_no_gap(technician, catalogue):
    skills.set_level(technician, catalogue["HYD"], 1)
    assert selectors.gaps(Employee.objects.filter(pk=technician.pk), Skill.objects.all()) == []


def test_single_holder_ignores_inactive_people(org, technician, other_technician, catalogue):
    skills.set_level(technician, catalogue["SOU"], 3)
    skills.set_level(other_technician, catalogue["SOU"], 4)
    skills.set_level(technician, catalogue["VAR"], 4)
    assert {row["skill"].code for row in selectors.single_holders(org)} == {"VAR"}
    employees.deactivate(other_technician)
    risky = {row["skill"].code: row["holders"] for row in selectors.single_holders(org)}
    assert set(risky) == {"SOU", "VAR"}
    assert risky["SOU"] == [technician]


def test_single_holder_by_site(org, site, other_site, technician, make_employee, catalogue):
    elsewhere = make_employee("S0001", "Imen", "Saidi", site=other_site)
    skills.set_level(technician, catalogue["SOU"], 3)
    skills.set_level(elsewhere, catalogue["SOU"], 3)
    assert "SOU" not in {row["skill"].code for row in selectors.single_holders(org)}
    on_site = {row["skill"].code for row in selectors.single_holders(org, site=site)}
    assert "SOU" in on_site
