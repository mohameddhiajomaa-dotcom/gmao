"""Lot 28.1 (E83) : score de santé d'une machine (mesures, pannes, backlog, usure)."""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets.models import Asset
from apps.monitoring.models import Measurement, MeasurementPoint
from apps.monitoring.services import health
from apps.work.models import BaseState, FailureCode, WorkOrder

pytestmark = pytest.mark.django_db
S = BaseState


def ago(days=0, hours=0):
    return timezone.now() - timedelta(days=days, hours=hours)


def set_point(point, status, at):
    MeasurementPoint.objects.filter(pk=point.pk).update(last_status=status, last_measured_at=at)
    Measurement.objects.create(point=point, value=1, measured_at=at, status=status)


def failure(make_wo, org, days_ago):
    """Défaillance au sens des indicateurs : correctif clôturé avec codes, daté par l'arrêt."""
    wo = make_wo()
    WorkOrder.objects.filter(pk=wo.pk).update(
        base_state=S.CLOSED,
        failure_class=FailureCode.objects.get(organisation=org, code="MEC"),
        downtime_start=ago(days_ago),
    )
    return wo


def one(machine, **kwargs):
    return health.compute_many([machine], **kwargs)[machine.pk]


def test_perfect_new_machine_scores_100(machine):
    Asset.objects.filter(pk=machine.pk).update(commissioning_date=timezone.localdate())
    machine.refresh_from_db()
    result = one(machine)
    assert result.score == 100
    assert result.band == "GOOD"
    assert result.components["measurements"]["present"] is False
    assert set(result.weights) == {"failures", "backlog", "wear"}


def test_alarm_point_and_warning_point(machine, make_point):
    set_point(make_point("VIB-1"), "WARNING", ago(hours=2))
    assert one(machine).components["measurements"]["score"] == 50
    set_point(make_point("VIB-2"), "ALARM", ago(hours=1))
    measured = one(machine).components["measurements"]
    assert (measured["score"], measured["alarm"], measured["warning"]) == (0, ["VIB-2"], ["VIB-1"])


def test_stale_point_is_ignored_and_weights_renormalised(machine, make_point):
    set_point(make_point("VIB-1"), "ALARM", ago(days=40))
    result = one(machine)
    assert result.components["measurements"]["present"] is False
    assert result.components["measurements"]["stale"] == ["VIB-1"]
    assert "measurements" not in result.weights


def test_failures_use_the_kpi_definition_and_open_breakdown_counts_in_backlog(
    machine, make_wo, org, move, manager_user
):
    failure(make_wo, org, 30)
    failure(make_wo, org, 200)
    failure(make_wo, org, 400)  # plus de 12 mois
    move(make_wo(), manager_user, S.APPROVED)  # correctif ouvert : backlog seulement
    make_wo()  # brouillon : ignoré
    result = one(machine)
    assert result.components["failures"]["count"] == 2
    assert result.components["failures"]["score"] == 70
    assert result.components["backlog"]["open_correctives"] == 1
    assert result.components["backlog"]["score"] == 80


def test_backlog_penalties(machine, make_wo, manager_user, move, org):
    from apps.core.models import LookupValue

    prev = LookupValue.objects.get(organisation=org, domain="wo_type", code="PREV")
    late = move(make_wo(wo_type=prev, due_date=ago(3)), manager_user, S.APPROVED)
    move(make_wo(wo_type=prev, due_date=ago(-5)), manager_user, S.APPROVED)
    move(make_wo(), manager_user, S.APPROVED)
    move(make_wo(), manager_user, S.APPROVED)
    make_wo()  # brouillon : ignoré
    backlog = one(machine).components["backlog"]
    assert (backlog["open_correctives"], backlog["overdue_others"]) == (2, 1)
    assert backlog["score"] == 100 - 40 - 10
    assert late.base_state == S.APPROVED


def test_wear_mixes_age_and_component_life(machine, component):
    Asset.objects.filter(pk=machine.pk).update(
        commissioning_date=timezone.localdate() - timedelta(days=round(365.25 * 10))
    )
    Asset.objects.filter(pk=component.pk).update(
        expected_life_value=Decimal(1000), expected_life_unit="HOURS", usage_since_install=600
    )
    machine.refresh_from_db()
    wear = one(machine).components["wear"]
    assert (wear["age_pct"], wear["components_pct"]) == (50, 60)
    assert wear["score"] == 45
    assert wear["most_worn"]["code"] == component.code


def test_as_of_date_uses_dated_data(machine, make_point, make_wo, org):
    point = make_point("VIB-1")
    set_point(point, "ALARM", ago(hours=1))
    Measurement.objects.create(point=point, value=1, measured_at=ago(days=10), status="NORMAL")
    failure(make_wo, org, 2)
    then = one(machine, as_of=ago(days=5))
    assert then.components["measurements"]["score"] == 100
    assert then.components["failures"]["count"] == 0


def test_bands():
    assert [health.band(value) for value in (0, 39, 40, 69, 70, 100)] == [
        "CRITICAL",
        "CRITICAL",
        "WATCH",
        "WATCH",
        "GOOD",
        "GOOD",
    ]


def test_compute_many_query_count_is_bounded(site, line, press, django_assert_max_num_queries):
    from apps.assets.services import assets

    machines = [
        assets.create_asset(
            site=site,
            node_type="MACHINE",
            location=line,
            asset_class=press,
            code=f"M-{index}",
            name="M",
        )
        for index in range(12)
    ]
    with django_assert_max_num_queries(8):
        results = health.compute_many(machines)
    assert len(results) == 12 and date.today()


def test_alarm_or_breakdown_caps_the_score(machine, make_point):
    Asset.objects.filter(pk=machine.pk).update(commissioning_date=timezone.localdate())
    machine.refresh_from_db()
    set_point(make_point("VIB-1"), "ALARM", ago(hours=1))
    result = one(machine)
    assert (result.score, result.band, result.components["caps"]) == (39, "CRITICAL", ["ALARM"])
    MeasurementPoint.objects.update(last_status="WARNING")
    Measurement.objects.update(status="WARNING")
    assert one(machine).score <= 69
    Asset.objects.filter(pk=machine.pk).update(status="BROKEN_DOWN")
    machine.refresh_from_db()
    result = one(machine)
    assert result.score <= 39 and "BROKEN_DOWN" in result.components["caps"]
