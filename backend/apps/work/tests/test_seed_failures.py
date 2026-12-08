"""Jeu de démonstration du bloc 1 : synonymes, symptômes, défaillances à classer."""

import pytest
from django.core import mail

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.work.models import FailureCode, WorkOrder, WorkRequest
from apps.work.seed import seed_work, seed_work_history
from apps.work.seed_failures import seed_failures

pytestmark = pytest.mark.django_db


def test_the_failures_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_work_history(org)
    mail.outbox.clear()
    summary = seed_failures(org)
    assert seed_failures(org) == summary
    leak = FailureCode.objects.get(organisation=org, code="MEC-FUI")
    assert "Dégagement d'huile" in leak.synonyms
    pending = WorkOrder.objects.filter(organisation=org, failure_to_classify=True)
    assert pending.count() == 3
    assert all(order.failure_observed and order.failure_problem_id is None for order in pending)
    assert WorkRequest.objects.filter(organisation=org, symptom__isnull=False).count() >= 10
    assert mail.outbox == []
