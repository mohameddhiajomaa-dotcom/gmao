from datetime import date, timedelta

import pytest
from django.utils import timezone

from apps.analytics.services import reliability
from apps.analytics.services.scope import Scope
from apps.assets.models import Asset

from .conftest import JANUARY, at

pytestmark = pytest.mark.django_db


def january(*sites, **fields):
    return Scope(
        site_ids=tuple(site.pk for site in sites), start=JANUARY[0], end=JANUARY[1], **fields
    )


def test_metrics_known_dataset(site, machine, component, make_work_order):
    make_work_order(machine, downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 10)))  # A : 2 h
    make_work_order(component, downtime=(at(2026, 1, 12, 6), at(2026, 1, 12, 10)))  # B : 4 h
    make_work_order(machine, started=at(2026, 1, 20, 8))  # C : sans arrêt
    # Ne sont pas des défaillances de janvier :
    make_work_order(machine, state="COMPLETED", started=at(2026, 1, 15, 8))
    make_work_order(machine, downtime=(at(2025, 12, 10, 8), at(2025, 12, 10, 9)))
    make_work_order(machine, state="CANCELLED", downtime=(at(2026, 1, 8, 8), at(2026, 1, 8, 11)))
    make_work_order(machine, coded=False, started=at(2026, 1, 22, 8))
    # Arrêt d'un amélioratif : pas une défaillance, mais du temps de fonctionnement en moins.
    make_work_order(
        machine, category="IMPROVEMENT", downtime=(at(2026, 1, 25, 8), at(2026, 1, 25, 9))
    )

    metrics = reliability.metrics(january(site))

    assert metrics["machines"] == 1
    assert metrics["failures"] == 3
    assert metrics["downtime_hours"] == 6.0
    assert metrics["operating_hours"] == 293.0
    assert metrics["mtbf_hours"] == 97.7
    assert metrics["mttr_hours"] == 2.0
    assert metrics["availability"] == 0.9799


def test_machine_scope_includes_its_components(site, machine, component, make_work_order):
    make_work_order(component, downtime=(at(2026, 1, 12, 6), at(2026, 1, 12, 10)))
    assert reliability.metrics(january(site, asset=machine))["failures"] == 1
    component_scope = january(site, asset=component)
    assert reliability.metrics(component_scope)["failures"] == 1
    assert reliability.metrics(component_scope)["operating_hours"] == 296.0  # celles de M1


def test_no_failure_means_full_availability(site, machine):
    metrics = reliability.metrics(january(site))
    assert metrics["operating_hours"] == 300.0
    assert metrics["mtbf_hours"] is None
    assert metrics["mttr_hours"] is None
    assert metrics["availability"] == 1.0


def test_no_machine_means_empty(site, machine, line2):
    metrics = reliability.metrics(january(site, location=line2))
    assert metrics["machines"] == 0
    assert metrics["failures"] == 0
    assert metrics["operating_hours"] == 0.0
    assert metrics["availability"] is None


def test_period_end_is_capped_at_now(site, machine):
    now = timezone.now()
    scope = Scope(site_ids=(site.pk,), start=now - timedelta(days=10), end=now + timedelta(days=30))
    assert scope.end <= timezone.now()
    assert abs(reliability.metrics(scope)["operating_hours"] - 100.0) <= 0.2


def test_commissioned_during_the_period(site, make_machine):
    make_machine("M9", commissioning_date=date(2026, 1, 16))
    assert reliability.metrics(january(site))["operating_hours"] == 150.0


def test_downtime_straddling_the_period_is_clipped(site, machine, make_work_order):
    make_work_order(
        machine, category="IMPROVEMENT", downtime=(at(2025, 12, 31, 22), at(2026, 1, 1, 2))
    )
    metrics = reliability.metrics(january(site))
    assert metrics["operating_hours"] == 298.0
    assert metrics["failures"] == 0


def test_ongoing_stop_counts_until_now(site, machine, make_work_order):
    now = timezone.now()
    make_work_order(machine, state="IN_PROGRESS", downtime=(now - timedelta(days=2), None))
    scope = Scope(site_ids=(site.pk,), start=now - timedelta(days=10), end=now + timedelta(days=1))
    assert abs(reliability.metrics(scope)["operating_hours"] - 52.0) <= 0.2


def test_annual_hours_fallback(make_machine):
    assert (
        reliability.annual_hours(make_machine("M7", annual_operating_hours=None, shifts_per_day=2))
        == 3520
    )
    assert reliability.annual_hours(make_machine("M8", annual_operating_hours=None)) == 1760


def test_decommissioned_machine_excluded(site, machine, make_work_order):
    make_work_order(machine, downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 10)))
    Asset.objects.filter(pk=machine.pk).update(status="DECOMMISSIONED")
    metrics = reliability.metrics(january(site))
    assert metrics["machines"] == 0
    assert metrics["failures"] == 0


def test_other_site_ignored(site, other_site, machine, make_machine, make_work_order):
    elsewhere = make_machine("S1", site=other_site, location=None)
    make_work_order(elsewhere, downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 10)))
    metrics = reliability.metrics(january(site))
    assert metrics["machines"] == 1
    assert metrics["failures"] == 0


def test_request_response_time(site, machine, make_request):
    make_request(machine, at(2026, 1, 3, 8), at(2026, 1, 3, 9))
    make_request(machine, at(2026, 1, 4, 8), at(2026, 1, 4, 11))
    make_request(machine, at(2026, 1, 6, 8))  # pas encore triée
    make_request(machine, at(2025, 12, 20, 8), at(2025, 12, 21, 8))  # hors période
    assert reliability.metrics(january(site))["request_response_hours"] == 2.0


def test_production_loss_sums_work_orders(site, machine, make_work_order):
    make_work_order(machine, downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 9)), costs={"loss": "100"})
    make_work_order(
        machine, downtime=(at(2026, 1, 9, 8), at(2026, 1, 9, 9)), costs={"loss": "50.5"}
    )
    make_work_order(
        machine, downtime=(at(2025, 12, 9, 8), at(2025, 12, 9, 9)), costs={"loss": "70"}
    )
    assert reliability.metrics(january(site))["production_loss"] == 150.5


def test_top_assets_order(site, machine, make_machine, make_work_order):
    second = make_machine("M2")
    make_machine("M3")
    make_work_order(machine, downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 9)))
    make_work_order(machine, started=at(2026, 1, 7, 8))
    make_work_order(second, downtime=(at(2026, 1, 6, 8), at(2026, 1, 6, 14)))

    rows = reliability.top_assets(january(site))

    assert [row["code"] for row in rows] == ["M1", "M2"]
    assert rows[0]["failures"] == 2
    assert rows[0]["downtime_hours"] == 1.0
    assert rows[1]["downtime_hours"] == 6.0
    assert reliability.top_assets(january(site), limit=1)[0]["code"] == "M1"
