"""Jeu de démonstration du lot 23.1 : accueils sécurité, EPI, profils externes."""

import pytest
from django.utils import timezone

from apps.core.seed import seed_core
from apps.people.models import Employee, ExternalWorkerProfile, PpeIssue, SafetyInduction
from apps.people.seed import seed_people
from apps.people.seed_safety import seed_safety, seed_safety_inductions
from apps.people.services import safety

pytestmark = pytest.mark.django_db


def test_seed_safety_twice():
    org = seed_core("Demo-2026!")
    seed_people(org)
    today = timezone.localdate()
    inductions = seed_safety_inductions(org)
    assert seed_safety_inductions(org) == "accueils sécurité : déjà présents"
    active = Employee.objects.filter(organisation=org, status="ACTIVE")
    assert inductions.startswith(f"accueils sécurité : {active.count()}")
    tarek = Employee.objects.get(organisation=org, employee_number="M0024")
    chokri = Employee.objects.get(organisation=org, employee_number="M0025")
    assert safety.induction_valid(chokri, chokri.site_id, today)
    summary = seed_safety(org)
    assert seed_safety(org) == "EPI : déjà présents"
    assert summary.startswith("EPI : ")
    assert PpeIssue.objects.filter(employee__organisation=org).count() >= 10
    assert PpeIssue.objects.filter(renewal_due_on__lt=today, returned_on__isnull=True).exists()
    assert ExternalWorkerProfile.objects.filter(employee__in=[tarek, chokri]).count() == 2
    assert safety.induction_valid(tarek, tarek.site_id, today)
    assert not safety.induction_valid(chokri, chokri.site_id, today)
    assert SafetyInduction.objects.filter(employee=chokri).count() == 1
