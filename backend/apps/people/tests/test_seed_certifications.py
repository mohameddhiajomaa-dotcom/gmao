"""Jeu de démonstration des habilitations, aptitudes et exigences d'OT (lot 14.2)."""

from datetime import timedelta

import pytest
from django.core import mail
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.models import Certification, MedicalFitness
from apps.people.seed import seed_people, seed_rates
from apps.people.seed_certifications import seed_certifications
from apps.people.seed_skills import seed_skills
from apps.work.models import WorkOrder
from apps.work.seed import seed_work

pytestmark = pytest.mark.django_db


def test_the_certifications_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_skills(org)
    mail.outbox.clear()
    summary = seed_certifications(org)
    assert seed_certifications(org) == summary
    today = timezone.localdate()
    rows = Certification.objects.filter(employee__organisation=org)
    assert rows.filter(expires_on__lt=today).count() == 1
    assert (
        rows.filter(expires_on__gte=today, expires_on__lte=today + timedelta(days=30)).count() == 3
    )
    assert (
        rows.filter(
            expires_on__gt=today + timedelta(days=30), expires_on__lte=today + timedelta(days=60)
        ).count()
        == 3
    )
    assert MedicalFitness.objects.filter(employee__organisation=org).count() >= 10
    demanding = WorkOrder.objects.filter(organisation=org).filter(
        required_certifications__isnull=False
    )
    assert demanding.exists()
    assert WorkOrder.objects.filter(organisation=org, requires_machine_qualification=True).exists()
    assert mail.outbox == []
