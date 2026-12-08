"""Le jeu de démonstration donne des indicateurs qui ont du sens (lot 7.1)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.analytics.services import costs, reliability
from apps.analytics.services.scope import Scope
from apps.assets.seed import seed_assets
from apps.core.models import Site
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_demo_indicators():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_items(org)
    seed_assets(org)
    seed_people(org)
    seed_rates(org)
    seed_work(org)
    seed_work_history(org)
    site = Site.objects.get(organisation=org, code="SFX")
    now = timezone.now()
    scope = Scope(site_ids=(site.pk,), start=now - timedelta(days=365), end=now)

    metrics = reliability.metrics(scope)
    assert metrics["failures"] >= 15
    assert 0.95 <= metrics["availability"] <= 1
    assert metrics["mtbf_hours"] is not None
    assert metrics["mttr_hours"] is not None

    top = [row["code"] for row in reliability.top_assets(scope, limit=5)]
    assert {"PR-250", "CP-01", "RS-03"} <= set(top)

    months = costs.by_month(scope)
    assert sum(1 for row in months if row["total"] > 0) >= 10
    lines = costs.breakdown(scope, by="line")
    assert sum(row["total"] for row in lines) == costs.totals(scope)["total"]
