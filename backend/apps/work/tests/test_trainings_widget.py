"""Lot 24.1 (E79) : widget « Formations à venir » et modèle d'accueil RH."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.widgets import REGISTRY, ROLE_DEFAULTS, WidgetFilters
from apps.people.models import Training
from apps.people.services import trainings

pytestmark = pytest.mark.django_db


def test_upcoming_trainings(make_member, site, technician):
    hr = make_member("hr", site)
    today = timezone.localdate()
    for title, days in (("SST", 5), ("Lean", 45), ("Variateurs", -3)):
        row = trainings.save_training(
            Training(
                site=site,
                title=title,
                starts_on=today + timedelta(days=days),
                duration_hours=Decimal(7),
            ),
            actor=hr,
        )
        trainings.add_participants(row, [technician], actor=hr)
    data = REGISTRY["upcoming_trainings"].render(hr, WidgetFilters())
    assert [item["title"] for item in data["items"]] == ["Variateurs", "SST"]
    assert data["items"][0]["overdue"] is True and data["items"][0]["kind"] == "training"
    assert {row["key"]: row["value"] for row in data["values"]} == {"next_30": 1, "to_close": 1}
    assert "upcoming_trainings" in ROLE_DEFAULTS["hr"]
    assert not REGISTRY["upcoming_trainings"].available(make_member("storekeeper", site))
