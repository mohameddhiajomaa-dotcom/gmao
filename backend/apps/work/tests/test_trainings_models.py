"""Lot 24.1 (E79) : formations, participations, budget — contraintes et droits."""

from datetime import date
from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction

from apps.core.rbac import has_perm_somewhere
from apps.people.models import Training, TrainingBudget, TrainingParticipation, TrainingStatus

pytestmark = pytest.mark.django_db


def make_training(site, **fields):
    data = {
        "organisation": site.organisation,
        "site": site,
        "title": "Hydraulique industrielle",
        "plan_year": 2026,
        "starts_on": date(2026, 3, 2),
        "duration_hours": Decimal(14),
        "cost": Decimal("1200.000"),
    }
    data.update(fields)
    return Training.objects.create(**data)


def test_defaults_and_constraints(site, technician):
    training = make_training(site)
    assert training.status == TrainingStatus.PLANNED
    participation = TrainingParticipation.objects.create(training=training, employee=technician)
    assert participation.result == "PENDING" and participation.applied == ""
    with pytest.raises(IntegrityError), transaction.atomic():
        TrainingParticipation.objects.create(training=training, employee=technician)
    with pytest.raises(IntegrityError), transaction.atomic():
        make_training(site, ends_on=date(2026, 3, 1))
    with pytest.raises(IntegrityError), transaction.atomic():
        make_training(site, target_level=5)
    with pytest.raises(IntegrityError), transaction.atomic():
        TrainingParticipation.objects.filter(pk=participation.pk).update(evaluation=6)
    TrainingBudget.objects.create(
        organisation=site.organisation, site=site, year=2026, amount=Decimal(9000)
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        TrainingBudget.objects.create(
            organisation=site.organisation, site=site, year=2026, amount=Decimal(1)
        )


def test_rights(make_member, site, technician_user, manager_user):
    hr = make_member("hr", site)
    for user in (hr, manager_user):
        assert has_perm_somewhere(user, "people.add_training"), user
        assert has_perm_somewhere(user, "people.validate_trainingparticipation"), user
    assert has_perm_somewhere(technician_user, "people.view_training")
    assert not has_perm_somewhere(technician_user, "people.add_training")
    assert not has_perm_somewhere(make_member("storekeeper", site), "people.view_training")
    assert has_perm_somewhere(make_member("management"), "people.view_trainingparticipation")
    team_leader = make_member("team_leader", site)
    assert not has_perm_somewhere(team_leader, "people.validate_trainingparticipation")
