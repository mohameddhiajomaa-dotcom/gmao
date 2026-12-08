"""Jeu de démonstration des compétences et formations machine (lot 14.1)."""

import pytest

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.models import Employee, MachineQualification, Skill, Team
from apps.people.seed import seed_people, seed_rates
from apps.people.seed_skills import seed_skills
from apps.people.selectors import skills as selectors

pytestmark = pytest.mark.django_db


def test_the_skills_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    summary = seed_skills(org)
    assert seed_skills(org) == summary
    assert summary.startswith("compétences : ")
    assert Skill.objects.filter(organisation=org).count() >= 15
    risky = {row["skill"].code for row in selectors.single_holders(org)}
    assert {"SOUD", "ROB"} <= risky
    team = Team.objects.get(site__organisation=org, code="EQ-MEC")
    matrix = selectors.matrix(
        Employee.objects.filter(team=team), Skill.objects.filter(organisation=org)
    )
    assert any(cell["level"] for row in matrix["rows"] for cell in row["cells"])
    assert selectors.gaps(
        Employee.objects.filter(team=team), Skill.objects.filter(organisation=org)
    )
    authorized = MachineQualification.objects.filter(employee__organisation=org, level="AUTHORIZED")
    assert authorized.count() >= 6
