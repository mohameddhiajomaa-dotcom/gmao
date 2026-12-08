"""Lot 29.1 (E85) : anomalies (Isolation Forest) et durée de vie résiduelle par point de mesure.

Les scores exacts d'Isolation Forest dépendent de la version de scikit-learn : on teste les
comportements (dérive signalée, série plate non signalée, données insuffisantes)."""

import json
import random
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest
from django.utils import timezone

from apps.monitoring.models import Measurement, MeasurementPoint, MlModel, Prediction
from apps.monitoring.services import predictive

pytestmark = pytest.mark.django_db
TZ = ZoneInfo("Africa/Tunis")


def today():
    return timezone.localdate()


def fill(point, values, *, per_day=4, noise=0.0, seed=1):
    """Relevés de `len(values)` jours finissant aujourd'hui : `values[i]` est la moyenne du jour
    (bruit gaussien d'écart-type `noise` autour), relevés entre 0 h 10 et 0 h 40 (heure locale)."""
    rng = random.Random(seed)  # noqa: S311
    end = today()
    rows = []
    for index, base in enumerate(values):
        day = end - timedelta(days=len(values) - 1 - index)
        for k in range(per_day):
            at = datetime.combine(day, time(0, 10 + 10 * k), tzinfo=TZ)
            value = base + (rng.gauss(0, noise) if noise else 0)
            rows.append(
                Measurement(point=point, value=round(value, 4), measured_at=at, status="NORMAL")
            )
    Measurement.objects.bulk_create(rows)


def frame_of(point):
    return predictive.daily_frame(point, today())


def drift(days=30, start=2.4, rise=4.0):
    return [start + rise * (i / days) ** 1.6 for i in range(days)]


def test_daily_frame_groups_by_local_day(make_point):
    point = make_point()
    now_day = today()
    # 00 h 30 à Tunis = 23 h 30 UTC la veille : le relevé compte pour aujourd'hui.
    Measurement.objects.create(
        point=point,
        value=3,
        measured_at=datetime.combine(now_day, time(0, 30), tzinfo=TZ),
        status="NORMAL",
    )
    Measurement.objects.create(
        point=point,
        value=5,
        measured_at=datetime.combine(now_day - timedelta(days=1), time(23, 30), tzinfo=TZ),
        status="NORMAL",
    )
    frame = frame_of(point)
    assert list(frame.columns) == list(predictive.FEATURES)
    assert frame.loc[now_day, "mean"] == 3
    assert frame.loc[now_day - timedelta(days=1), "mean"] == 5
    assert frame.loc[now_day, "std"] == 0  # un seul relevé : écart-type nul, pas NaN
    assert not frame.isna().any().any()


def test_drift_is_flagged_and_flat_series_is_not(make_point):
    flat = make_point("VIB-1")
    fill(flat, [2.4] * 150, noise=0.25)
    drifting = make_point("VIB-2")
    fill(drifting, [2.4] * 120 + drift(), noise=0.25, seed=2)

    result = predictive.detect_anomalies(frame_of(drifting), today())
    assert result.status == "ANOMALY"
    assert today() - timedelta(days=30) <= result.since <= today()
    assert result.days[-1]["is_anomaly"] is True
    assert result.train_days >= 30

    assert predictive.detect_anomalies(frame_of(flat), today()).status == "NORMAL"


def test_isolated_anomalous_day_does_not_flag_the_point(make_point):
    point = make_point()
    values = [2.4] * 150
    values[-4] = 9.0  # un seul jour aberrant il y a 3 jours
    fill(point, values, noise=0.25)
    result = predictive.detect_anomalies(frame_of(point), today())
    spike = next(row for row in result.days if row["day"] == today() - timedelta(days=3))
    assert spike["is_anomaly"] is True
    assert result.status == "NORMAL"


def test_less_than_30_training_days_is_insufficient(make_point):
    young = make_point("VIB-1")
    fill(young, [2.4] * 50, noise=0.25)  # 20 jours de plus de 30 jours
    assert predictive.detect_anomalies(frame_of(young), today()).status == "INSUFFICIENT_DATA"
    empty = make_point("VIB-2")
    anomaly = predictive.detect_anomalies(frame_of(empty), today())
    rul = predictive.estimate_rul(frame_of(empty), empty, today())
    assert (anomaly.status, rul.status) == ("INSUFFICIENT_DATA", "INSUFFICIENT_DATA")


def test_rul_linear_trend_reaches_alarm(make_point):
    point = make_point(warning_high=Decimal("90"), alarm_high=Decimal("100"))
    fill(point, [60 + i for i in range(21)], noise=0.3)  # 1 par jour, 80 aujourd'hui
    rul = predictive.estimate_rul(frame_of(point), point, today())
    assert rul.status == "ESTIMATED"
    assert rul.model == "LINEAR"
    assert rul.threshold == 100
    assert 19 <= rul.days <= 21
    assert 0 < rul.low < rul.days < rul.high
    assert rul.projection[-1]["value"] == pytest.approx(100, abs=0.5)


def test_rul_exponential_kept_only_on_positive_values(make_point):
    growing = make_point("VIB-1", warning_high=Decimal("30"), alarm_high=Decimal("40"))
    fill(growing, [10 * 2.718281828 ** (0.05 * (i - 20)) for i in range(21)])
    rul = predictive.estimate_rul(frame_of(growing), growing, today())
    assert rul.model == "EXPONENTIAL"
    assert rul.days == pytest.approx(27.7, abs=0.5)  # ln(4) / 0,05

    crossing = make_point("VIB-2", warning_high=Decimal("15"), alarm_high=Decimal("20"))
    fill(crossing, [-5 + 0.5 * i for i in range(21)])  # passe par zéro
    rul = predictive.estimate_rul(frame_of(crossing), crossing, today())
    assert rul.model == "LINEAR"
    assert rul.days == pytest.approx(30, abs=0.5)


def test_rul_latest_bound_beyond_a_year_is_null(make_point):
    point = make_point(warning_high=Decimal("70"), alarm_high=Decimal("80"))
    # Pente 0,1 par jour, bruit alterné ± 0,53 : seuil dans ≈ 300 jours, borne haute > 365.
    fill(point, [48 + 0.1 * i + (0.53 if i % 2 else -0.53) for i in range(21)])
    rul = predictive.estimate_rul(frame_of(point), point, today())
    assert rul.status == "ESTIMATED"
    assert 250 < rul.days < 350
    assert 0 < rul.low < rul.days
    assert rul.high is None


def test_rul_reached_when_last_value_in_alarm(make_point):
    point = make_point()
    fill(point, [2.4] * 21, noise=0.1)
    MeasurementPoint.objects.filter(pk=point.pk).update(
        last_status="ALARM", last_measured_at=timezone.now(), last_value=Decimal("7.6")
    )
    point.refresh_from_db()
    rul = predictive.estimate_rul(frame_of(point), point, today())
    assert (rul.status, rul.days, rul.low) == ("REACHED", 0, 0)

    above = make_point("VIB-2")
    fill(above, [6.0 + 0.1 * i for i in range(21)])  # la tendance a déjà passé 7,1
    assert predictive.estimate_rul(frame_of(above), above, today()).status == "REACHED"


def test_rul_stable_when_flat_or_moving_away(make_point):
    flat = make_point("VIB-1")
    fill(flat, [2.4] * 21, noise=0.25)
    assert predictive.estimate_rul(frame_of(flat), flat, today()).status == "STABLE"
    falling = make_point("VIB-2")  # seuil haut seulement, valeurs en baisse
    fill(falling, [5 - 0.1 * i for i in range(21)])
    assert predictive.estimate_rul(frame_of(falling), falling, today()).status == "STABLE"


def test_rul_without_alarm_threshold(make_point):
    point = make_point(warning_high=None, alarm_high=None)
    fill(point, [2 + 0.1 * i for i in range(21)])
    assert predictive.estimate_rul(frame_of(point), point, today()).status == "NO_THRESHOLD"


def test_constant_values_do_not_crash(make_point):
    point = make_point()
    fill(point, [5.0] * 150)
    frame = frame_of(point)
    anomaly = predictive.detect_anomalies(frame, today())
    rul = predictive.estimate_rul(frame, point, today())
    assert anomaly.status == "NORMAL"
    assert rul.status == "STABLE"
    json.dumps(anomaly.as_dict(), default=str, allow_nan=False)
    json.dumps(rul.as_dict(), default=str, allow_nan=False)


def test_run_point_twice_same_day_rewrites_predictions(make_point):
    point = make_point()
    fill(point, [2.4] * 150, noise=0.25)
    predictive.run_point(point)
    predictive.run_point(point)
    forest = MlModel.objects.get(point=point, model_type="ISOLATION_FOREST")
    rul = MlModel.objects.get(point=point, model_type="RUL")
    assert forest.version == 2
    assert forest.artifact_path == ""
    assert forest.metrics["status"] == "NORMAL"
    assert forest.metrics["train_days"] >= 30
    assert Prediction.objects.filter(model=forest).count() == 60
    assert Prediction.objects.filter(model=rul).count() == 1
    assert Prediction.objects.get(model=rul).details["status"] == "STABLE"


def test_machine_predictions_include_component_points(machine, component, make_point):
    on_machine = make_point("VIB-1")
    fill(on_machine, [2.4] * 150, noise=0.25)
    on_component = make_point(
        "TEMP-1", asset=component, warning_high=Decimal("90"), alarm_high=Decimal("100")
    )
    fill(on_component, [2.4] * 129 + [60 + i for i in range(21)], noise=0.3, seed=3)
    assert predictive.run_machines([machine]) == 2
    body = predictive.machine_predictions(machine)
    assert [row["point"]["code"] for row in body["points"]] == ["TEMP-1", "VIB-1"]
    shortest = body["summary"]["shortest_rul"]
    assert shortest["code"] == "TEMP-1"
    assert 19 <= shortest["days"] <= 21
    assert body["summary"]["points"] == 2
    assert body["computed_at"] is not None
