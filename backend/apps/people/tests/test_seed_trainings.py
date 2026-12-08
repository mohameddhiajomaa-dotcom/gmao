"""Jeu de démonstration du lot 24.1 : budgets, formations réalisées et prévues, sans effet sur
les besoins de formation des autres jeux."""

import pytest

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.models import (
    Employee,
    EmployeeSkill,
    Training,
    TrainingBudget,
    TrainingParticipation,
)
from apps.people.seed import seed_people, seed_rates
from apps.people.seed_skills import seed_skills
from apps.people.seed_trainings import seed_trainings
from apps.people.services.skills import skill_gaps

pytestmark = pytest.mark.django_db


def test_seed_trainings_twice_without_changing_needs():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_skills(org)
    people = list(Employee.objects.filter(organisation=org, status="ACTIVE").order_by("pk"))
    before = [(p.pk, [(s.pk, lvl) for s, lvl, _t in m]) for p, m in skill_gaps(people)]
    levels = sorted(EmployeeSkill.objects.values_list("employee_id", "skill_id", "level"))
    summary = seed_trainings(org)
    assert summary.startswith("formations : ")
    assert seed_trainings(org) == "formations : déjà présentes"
    assert [(p.pk, [(s.pk, lvl) for s, lvl, _t in m]) for p, m in skill_gaps(people)] == before
    assert sorted(EmployeeSkill.objects.values_list("employee_id", "skill_id", "level")) == levels
    trainings = Training.objects.filter(organisation=org)
    assert set(trainings.values_list("status", flat=True)) == {"DONE", "PLANNED"}
    assert trainings.filter(status="PLANNED", skill__isnull=False).exists()
    assert TrainingParticipation.objects.filter(validated_at__isnull=False).exists()
    assert TrainingBudget.objects.filter(organisation=org).count() >= 2
