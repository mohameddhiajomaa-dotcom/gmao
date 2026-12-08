"""Prédictif (lot 29.1, E85 ; SPEC 13) : anomalies et durée de vie résiduelle par point de mesure.

- **Jours** : relevés agrégés par jour local (fuseau de l'organisation) avec pandas : moyenne et
  écart-type du jour (l'amplitude double l'écart-type ; l'écart aux jours précédents dilue une
  dérive lente, premier signe d'une panne qui vient : essai sur le jeu, journal du lot 29.1).
- **Anomalies** : Isolation Forest (scikit-learn) entraîné sur les jours de plus de 30 jours
  (180 au plus, 30 au moins), qui note les 60 derniers jours ; un point est « en anomalie » si
  au moins 3 des 7 derniers jours relevés sont anormaux.
- **Durée de vie résiduelle** : tendance des moyennes des 21 derniers jours (10 jours relevés au
  moins), linéaire ou exponentielle (l'exponentielle seulement sur des valeurs positives ; R² des
  deux sur les valeurs d'origine), prolongée jusqu'au seuil d'alarme ; intervalle par la pente
  ± 1,96 erreur type ; au-delà d'un an, la borne haute est `None`.

Les modèles sont ré-entraînés à chaque passage (pas de fichier). pandas et scikit-learn sont
importés dans les fonctions : Django démarre sans les charger."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models.functions import Substr
from django.utils import timezone

from apps.monitoring.models import (
    Measurement,
    MeasurementPoint,
    MlModel,
    ModelType,
    PointStatus,
    Prediction,
)

FEATURES = ("mean", "std")
TRAIN_MIN_AGE = 30  # jours : l'entraînement ne voit que les jours plus anciens
TRAIN_MAX_DAYS = 180
TRAIN_MIN_DAYS = 30
SCORED_DAYS = 60
RECENT_DAYS = 7
RECENT_MIN = 3
QUIET_DAYS = 7  # jours normaux qui séparent deux épisodes d'anomalie
CONTAMINATION = 0.02
TREES = 200
SEED = 29
RUL_WINDOW = 21
RUL_MIN_DAYS = 10
RUL_MIN_R2 = 0.5
HORIZON = 365
Z = 1.96
LOOKBACK = TRAIN_MIN_AGE + TRAIN_MAX_DAYS
ROOT_LENGTH = 32
ESTIMABLE = ("ESTIMATED", "REACHED")
NOT_COMPUTED = "NOT_COMPUTED"


def _tz(point: MeasurementPoint) -> ZoneInfo:
    return ZoneInfo(getattr(point.organisation, "timezone", "") or settings.TIME_ZONE)


def _iso(value):
    """Valeurs lisibles en JSON (dates en ISO)."""
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, dict):
        return {key: _iso(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_iso(item) for item in value]
    return value


def daily_frame(point: MeasurementPoint, today: date):
    """Variables quotidiennes du point (index : jours locaux triés, colonnes `FEATURES`)."""
    import pandas as pd

    tz = _tz(point)
    start = datetime.combine(today - timedelta(days=LOOKBACK), time.min, tzinfo=tz)
    rows = Measurement.objects.filter(point=point, measured_at__gte=start).values_list(
        "measured_at", "value"
    )
    data = pd.DataFrame(
        [(timezone.localtime(at, tz).date(), float(value)) for at, value in rows],
        columns=["day", "value"],
    )
    if data.empty:
        return pd.DataFrame(columns=list(FEATURES), dtype=float)
    grouped = data.groupby("day")["value"]
    frame = pd.DataFrame({"mean": grouped.mean(), "std": grouped.std(ddof=0)})
    return frame[list(FEATURES)]


def _between(frame, after: date | None = None, until: date | None = None):
    mask = [
        (after is None or day > after) and (until is None or day <= until) for day in frame.index
    ]
    return frame.loc[mask] if len(frame) else frame


@dataclass
class AnomalyResult:
    status: str  # NORMAL, ANOMALY, INSUFFICIENT_DATA
    since: date | None = None
    recent: int = 0
    threshold: float | None = None
    train_from: date | None = None
    train_to: date | None = None
    train_days: int = 0
    days: list[dict] = field(default_factory=list)  # {day, mean, score, is_anomaly}

    def as_dict(self) -> dict:
        return asdict(self)


def _episode_start(days: list[dict]) -> date | None:
    """Premier jour de l'épisode d'anomalie en cours (jours anormaux séparés de moins de
    `QUIET_DAYS` jours normaux)."""
    start, quiet = None, 0
    for row in reversed(days):
        if row["is_anomaly"]:
            start, quiet = row["day"], 0
        else:
            quiet += 1
            if quiet >= QUIET_DAYS and start is not None:
                break
    return start


def detect_anomalies(frame, today: date) -> AnomalyResult:
    train = _between(frame, until=today - timedelta(days=TRAIN_MIN_AGE)).tail(TRAIN_MAX_DAYS)
    scored = _between(frame, after=today - timedelta(days=SCORED_DAYS))
    if len(train) < TRAIN_MIN_DAYS or scored.empty:
        return AnomalyResult(status="INSUFFICIENT_DATA", train_days=len(train))
    from sklearn.ensemble import IsolationForest

    forest = IsolationForest(n_estimators=TREES, contamination=CONTAMINATION, random_state=SEED)
    forest.fit(train.to_numpy())
    values = scored.to_numpy()
    scores = -forest.score_samples(values)  # plus haut = plus anormal
    flags = forest.predict(values) == -1
    days = [
        {
            "day": day,
            "mean": round(float(mean), 4),
            "score": round(float(score), 4),
            "is_anomaly": bool(flag),
        }
        for day, mean, score, flag in zip(scored.index, scored["mean"], scores, flags, strict=True)
    ]
    recent = sum(1 for row in days[-RECENT_DAYS:] if row["is_anomaly"])
    anomalous = recent >= RECENT_MIN
    return AnomalyResult(
        status="ANOMALY" if anomalous else "NORMAL",
        since=_episode_start(days) if anomalous else None,
        recent=recent,
        threshold=round(float(-forest.offset_), 4),
        train_from=train.index[0],
        train_to=train.index[-1],
        train_days=len(train),
        days=days,
    )


@dataclass
class RulResult:
    # ESTIMATED, REACHED, STABLE, NO_THRESHOLD, INSUFFICIENT_DATA
    status: str
    days: float | None = None
    low: float | None = None
    high: float | None = None  # None : au-delà d'un an (ou sans objet)
    threshold: float | None = None
    model: str | None = None  # LINEAR, EXPONENTIAL
    r2: float | None = None
    projection: list[dict] = field(default_factory=list)  # {day, value}

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass
class _Fit:
    model: str
    intercept: float
    slope: float
    se: float
    r2: float

    def value_at(self, t: float) -> float:
        value = self.intercept + self.slope * t
        return math.exp(value) if self.model == "EXPONENTIAL" else value

    def space(self, value: float) -> float:
        return math.log(value) if self.model == "EXPONENTIAL" else value


def _fit(x, target, y, model: str) -> _Fit:
    """Droite de `target` en fonction de `x` ; R² sur les valeurs d'origine `y`."""
    import numpy as np

    slope, intercept = np.polyfit(x, target, 1)
    fitted = intercept + slope * x
    count = len(x)
    sxx = float(((x - x.mean()) ** 2).sum())
    residual = float(((target - fitted) ** 2).sum())
    se = math.sqrt(residual / (count - 2) / sxx) if count > 2 and sxx > 0 else 0.0
    predicted = np.exp(fitted) if model == "EXPONENTIAL" else fitted
    total = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - float(((y - predicted) ** 2).sum()) / total if total > 0 else 0.0
    return _Fit(model, float(intercept), float(slope), se, r2)


def _breached(point: MeasurementPoint, value) -> float | None:
    if point.alarm_high is not None and value is not None and value >= point.alarm_high:
        return float(point.alarm_high)
    if point.alarm_low is not None and value is not None and value <= point.alarm_low:
        return float(point.alarm_low)
    return float(point.alarm_high if point.alarm_high is not None else point.alarm_low)


def estimate_rul(frame, point: MeasurementPoint, today: date) -> RulResult:
    import numpy as np

    high, low = point.alarm_high, point.alarm_low
    if high is None and low is None:
        return RulResult(status="NO_THRESHOLD")
    recent = point.last_measured_at is not None and point.last_measured_at >= (
        timezone.now() - timedelta(days=RUL_WINDOW)
    )
    if point.last_status == PointStatus.ALARM and recent:
        return RulResult(
            status="REACHED", days=0, low=0, high=0, threshold=_breached(point, point.last_value)
        )
    window = _between(frame, after=today - timedelta(days=RUL_WINDOW))
    if len(window) < RUL_MIN_DAYS:
        return RulResult(status="INSUFFICIENT_DATA")
    last = float(window["mean"].iloc[-1])
    if (high is not None and last >= high) or (low is not None and last <= low):
        return RulResult(status="REACHED", days=0, low=0, high=0, threshold=_breached(point, last))
    x = np.array([(day - today).days for day in window.index], dtype=float)
    y = window["mean"].to_numpy(dtype=float)
    fits = [_fit(x, y, y, "LINEAR")]
    if (y > 0).all():
        fits.append(_fit(x, np.log(y), y, "EXPONENTIAL"))
    best = max(fits, key=lambda fit: fit.r2)  # à égalité, la droite (première)
    stable = RulResult(status="STABLE", model=best.model, r2=round(best.r2, 3))
    if best.r2 < RUL_MIN_R2 or best.slope == 0:
        return stable
    threshold = (
        float(high)
        if best.slope > 0 and high is not None
        else float(low)
        if best.slope < 0 and low is not None
        else None
    )
    if threshold is None or (best.model == "EXPONENTIAL" and threshold <= 0):
        return stable
    distance = best.space(threshold) - best.intercept  # aujourd'hui (t = 0) → seuil
    days = distance / best.slope
    if days <= 0:
        return RulResult(status="REACHED", days=0, low=0, high=0, threshold=threshold)
    if days > HORIZON:
        return stable
    speed, margin = abs(best.slope), Z * best.se
    earliest = abs(distance) / (speed + margin)
    latest = abs(distance) / (speed - margin) if speed > margin else None
    if latest is not None and latest > HORIZON:
        latest = None
    projection = [
        {"day": today + timedelta(days=round(t)), "value": round(best.value_at(t), 4)}
        for t in np.linspace(x[0], days, 8)
    ]
    return RulResult(
        status="ESTIMATED",
        days=round(days, 1),
        low=round(earliest, 1),
        high=round(latest, 1) if latest is not None else None,
        threshold=threshold,
        model=best.model,
        r2=round(best.r2, 3),
        projection=projection,
    )


def _model(point: MeasurementPoint, model_type: str) -> MlModel:
    return MlModel.objects.get_or_create(
        point=point,
        model_type=model_type,
        defaults={"organisation_id": point.organisation_id, "asset_id": point.asset_id},
    )[0]


def run_point(point: MeasurementPoint, today: date | None = None):
    """Entraîne et note un point ; enregistre ses modèles et ses prédictions du jour."""
    today = today or timezone.localtime(timezone.now(), _tz(point)).date()
    frame = daily_frame(point, today)
    anomaly = detect_anomalies(frame, today)
    rul = estimate_rul(frame, point, today)
    now = timezone.now()
    with transaction.atomic():
        forest = _model(point, ModelType.ISOLATION_FOREST)
        forest.version += 1
        forest.asset_id = point.asset_id
        forest.features = list(FEATURES)
        forest.params = {
            "n_estimators": TREES,
            "contamination": CONTAMINATION,
            "random_state": SEED,
            "train_min_age_days": TRAIN_MIN_AGE,
            "scored_days": SCORED_DAYS,
        }
        summary = anomaly.as_dict()
        summary.pop("days")
        forest.metrics = _iso(summary)
        forest.trained_at = now
        forest.is_active = anomaly.status != "INSUFFICIENT_DATA"
        forest.save()
        if anomaly.days:
            Prediction.objects.filter(model=forest, day__gte=anomaly.days[0]["day"]).delete()
            Prediction.objects.bulk_create(
                Prediction(
                    model=forest,
                    point=point,
                    asset_id=point.asset_id,
                    day=row["day"],
                    value_mean=row["mean"],
                    anomaly_score=row["score"],
                    is_anomaly=row["is_anomaly"],
                )
                for row in anomaly.days
            )
        regression = _model(point, ModelType.RUL)
        regression.version += 1
        regression.asset_id = point.asset_id
        regression.features = ["mean"]
        regression.params = {
            "window_days": RUL_WINDOW,
            "min_days": RUL_MIN_DAYS,
            "min_r2": RUL_MIN_R2,
            "horizon_days": HORIZON,
            "z": Z,
        }
        regression.metrics = {
            "status": rul.status,
            "model": rul.model,
            "r2": rul.r2,
            "threshold": rul.threshold,
        }
        regression.trained_at = now
        regression.is_active = rul.status not in ("INSUFFICIENT_DATA", "NO_THRESHOLD")
        regression.save()
        details = rul.as_dict()
        for key in ("days", "low", "high"):
            details.pop(key)
        Prediction.objects.update_or_create(
            model=regression,
            day=today,
            defaults={
                "point": point,
                "asset_id": point.asset_id,
                "value_mean": float(frame["mean"].iloc[-1]) if len(frame) else None,
                "rul_days": rul.days,
                "rul_low": rul.low,
                "rul_high": rul.high,
                "details": _iso(details),
            },
        )
    return anomaly, rul


def run_points(points, today: date | None = None) -> int:
    count = 0
    for point in points:
        run_point(point, today)
        count += 1
    return count


def points_of(machines) -> list[MeasurementPoint]:
    """Points actifs des machines (composants compris)."""
    keys = {machine.path[:ROOT_LENGTH] for machine in machines}
    return list(
        MeasurementPoint.objects.filter(is_active=True)
        .annotate(root=Substr("asset__path", 1, ROOT_LENGTH))
        .filter(root__in=keys)
        .select_related("organisation")
    )


def run_machines(machines, today: date | None = None) -> int:
    return run_points(points_of(machines), today)


def _anomaly_row(forest: MlModel | None, series: list[dict]) -> dict:
    metrics = (forest.metrics if forest else None) or {}
    return {
        "status": metrics.get("status", NOT_COMPUTED),
        "since": metrics.get("since"),
        "recent": metrics.get("recent", 0),
        "score": series[-1]["score"] if series else None,
        "threshold": metrics.get("threshold"),
        "train_from": metrics.get("train_from"),
        "train_to": metrics.get("train_to"),
        "train_days": metrics.get("train_days", 0),
    }


def _rul_row(prediction: Prediction | None) -> tuple[dict, list]:
    details = (prediction.details if prediction else None) or {}
    return (
        {
            "status": details.get("status", NOT_COMPUTED),
            "day": prediction.day if prediction else None,
            "days": prediction.rul_days if prediction else None,
            "low": prediction.rul_low if prediction else None,
            "high": prediction.rul_high if prediction else None,
            "threshold": details.get("threshold"),
            "model": details.get("model"),
            "r2": details.get("r2"),
        },
        details.get("projection", []),
    )


def _rank(row: dict) -> tuple:
    rul = row["rul"]
    days = rul["days"] if rul["status"] in ESTIMABLE else math.inf
    return (row["anomaly"]["status"] != "ANOMALY", days, row["point"]["code"])


def machine_predictions(machine) -> dict:
    """Prédictions enregistrées des points de la machine (composants compris), pour l'API."""
    points = list(
        MeasurementPoint.objects.filter(is_active=True, asset__path__startswith=machine.path)
        .select_related("unit", "asset")
        .order_by("code")
    )
    models = {
        (model.point_id, model.model_type): model
        for model in MlModel.objects.filter(point__in=points)
    }
    since = timezone.localdate() - timedelta(days=SCORED_DAYS)
    series = defaultdict(list)
    for row in (
        Prediction.objects.filter(
            point__in=points, model__model_type=ModelType.ISOLATION_FOREST, day__gt=since
        )
        .order_by("day")
        .values("point_id", "day", "value_mean", "anomaly_score", "is_anomaly")
    ):
        series[row["point_id"]].append(
            {
                "day": row["day"],
                "mean": row["value_mean"],
                "score": row["anomaly_score"],
                "is_anomaly": row["is_anomaly"],
            }
        )
    latest = {
        prediction.point_id: prediction
        for prediction in Prediction.objects.filter(
            point__in=points, model__model_type=ModelType.RUL
        )
        .order_by("point_id", "-day")
        .distinct("point_id")
    }
    rows = []
    for point in points:
        rul, projection = _rul_row(latest.get(point.pk))
        rows.append(
            {
                "point": {
                    "id": point.pk,
                    "code": point.code,
                    "name": point.name,
                    "unit": point.unit.code if point.unit_id else "",
                    "asset_code": point.asset.code,
                    "alarm_low": point.alarm_low,
                    "alarm_high": point.alarm_high,
                },
                "anomaly": _anomaly_row(
                    models.get((point.pk, ModelType.ISOLATION_FOREST)), series[point.pk]
                ),
                "rul": rul,
                "series": series[point.pk],
                "projection": projection,
            }
        )
    rows.sort(key=_rank)
    trained = [model.trained_at for model in models.values() if model.trained_at]
    candidates = [row for row in rows if row["rul"]["status"] in ESTIMABLE]
    shortest = min(candidates, key=lambda row: row["rul"]["days"], default=None)
    return {
        "computed_at": max(trained, default=None),
        "summary": {
            "points": len(rows),
            "anomalous_points": sum(1 for row in rows if row["anomaly"]["status"] == "ANOMALY"),
            "shortest_rul": (
                {
                    "point": shortest["point"]["id"],
                    "code": shortest["point"]["code"],
                    "status": shortest["rul"]["status"],
                    "days": shortest["rul"]["days"],
                    "low": shortest["rul"]["low"],
                    "high": shortest["rul"]["high"],
                }
                if shortest
                else None
            ),
        },
        "points": rows,
    }
