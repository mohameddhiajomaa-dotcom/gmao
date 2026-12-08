from datetime import timedelta

import pytest
from django.db.models import Count
from django.utils import timezone

from apps.assets.models import Asset
from apps.assets.seed import seed_assets
from apps.core.models import Notification
from apps.core.seed import seed_core
from apps.core.services.notifications import notify, suppressed
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.people.services.rates import applicable_rate
from apps.work.models import TimeEntry, WorkOrder, WorkRequest
from apps.work.seed import seed_work, seed_work_history
from apps.work.services.closure import closure_check

pytestmark = pytest.mark.django_db


@pytest.fixture
def org():
    org = seed_core("Demo-2026!")
    seed_locations(org)
    seed_items(org)
    seed_assets(org)
    seed_people(org)
    seed_rates(org)
    seed_work(org)
    return org


def test_suppressed_creates_no_notification(admin):
    with suppressed():
        assert notify([admin], "WO_ASSIGNED", title="x") == []
    assert len(notify([admin], "WO_ASSIGNED", title="x")) == 1


def test_the_history_seed(org):
    broken_before = set(
        Asset.objects.filter(site__organisation=org, status="BROKEN_DOWN").values_list(
            "code", flat=True
        )
    )
    notifications_before = Notification.objects.count()
    summary = seed_work_history(org)
    assert summary == "50 DI et 42 OT d'historique sur 18 mois ; 60 DI et 50 OT au total"
    assert seed_work_history(org) == summary
    assert WorkRequest.objects.filter(organisation=org).count() == 60
    assert WorkOrder.objects.filter(organisation=org).count() == 50
    assert Notification.objects.count() == notifications_before

    history = WorkOrder.objects.filter(organisation=org, base_state__in=["CLOSED", "CANCELLED"])
    assert history.filter(base_state="CLOSED").count() == 38
    assert history.filter(base_state="CANCELLED").count() == 4
    closed = history.filter(base_state="CLOSED")
    correctives = closed.filter(wo_type__system_category="CORRECTIVE")
    assert correctives.count() == 36
    for work_order in correctives:
        assert all(row["ok"] for row in closure_check(work_order)), work_order.code
        assert work_order.total_cost > 0
    assert closed.filter(wo_type__system_category="IMPROVEMENT").count() == 2
    stopped = correctives.filter(production_stopped=True).count()
    assert 18 <= stopped <= 26  # environ 60 %

    now = timezone.now()
    assert not TimeEntry.objects.filter(ended_at__gt=now + timedelta(minutes=1)).exists()
    oldest = closed.order_by("actual_start").first().actual_start
    assert oldest <= now - timedelta(days=500)

    frequent = history.values("asset__code").annotate(n=Count("id")).filter(n__gte=6).count()
    assert frequent >= 3

    # Un pointage de 2025 garde le coût standard de 2025.
    entry = (
        TimeEntry.objects.filter(work_order__organisation=org, started_at__year=2025)
        .select_related("employee")
        .first()
    )
    assert entry is not None
    on = timezone.localdate(entry.started_at)
    assert entry.hourly_rate == applicable_rate(entry.employee, on)[0]  # E56

    # Règle 2 : la DI urgente du jour met PR-400 en panne ; l'historique n'en laisse aucune autre.
    broken_after = set(
        Asset.objects.filter(site__organisation=org, status="BROKEN_DOWN").values_list(
            "code", flat=True
        )
    )
    assert broken_after == broken_before | {"PR-400"}
    assert WorkRequest.objects.get(
        organisation=org, status="SUBMITTED", asset__code="PR-400"
    ).production_stopped
