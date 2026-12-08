"""Loi de Weibull (lot 29.2, E85 ; SPEC 12) : ajustement de β et η sur les temps entre
défaillances d'une machine ou d'un type de machine, et intervalle préventif recommandé.

- **Défaillances** : celles des indicateurs (correctifs clôturés avec codes, datés par le début
  de l'arrêt), composants compris ; hypothèse « réparé à neuf ».
- **Temps** en heures de fonctionnement : heures calendaires × heures annuelles de la machine
  ÷ 8 760 (comme le MTBF).
- **Début d'observation** de chaque machine : le plus tardif du début de la période, de sa mise
  en service et du début de l'historique de son site (le premier OT) — sinon une machine sans
  panne apporterait des années « sans panne » jamais enregistrées.
- Intervalles entre pannes successives = temps complets ; mise en service → 1re panne compté
  seulement si la mise en service est après le début de l'historique ; dernière panne (ou début
  d'observation) → fin = suspension.
- **Ajustement** : maximum de vraisemblance avec suspensions (`brentq` sur l'équation en β) ou
  régression sur les rangs (rangs ajustés de Johnson, rangs médians de Bernard).

numpy et scipy sont importés dans les fonctions : Django démarre sans les charger."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from django.db.models import Min
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics.services.reliability import annual_hours
from apps.analytics.services.scope import Scope, failures
from apps.assets.models import Asset, AssetStatus, NodeType
from apps.common.exceptions import BusinessRuleError
from apps.reliability.models import WeibullAnalysis, WeibullInterpretation, WeibullMethod
from apps.work.models import WorkOrder

HOURS_PER_YEAR = 8760
DEFAULT_YEARS = 5
MIN_COMPLETE = 3
FEW_FAILURES = 10
MIN_INTERVAL_HOURS = 1.0  # intervalles plus courts : doublons de la même panne
INFANT_BELOW = 0.9
WEAR_OUT_ABOVE = 1.2
TARGET_RANGE = (0.5, 0.99)
BETA_BOUNDS = (0.01, 1000.0)


@dataclass
class Observations:
    complete: list[float] = field(default_factory=list)
    suspensions: list[float] = field(default_factory=list)
    observed_from: datetime | None = None
    failures: int = 0
    operating_hours: float = 0.0
    annual_hours: float = 0.0
    machines: list[str] = field(default_factory=list)


def _history_starts(site_ids) -> dict:
    """Début de l'historique enregistré de chaque site : le plus ancien de ses OT (création,
    début réel ou début d'arrêt)."""
    starts = {}
    rows = (
        WorkOrder.objects.filter(site_id__in=site_ids)
        .values("site_id")
        .annotate(
            created=Min("created_at"), started=Min("actual_start"), stopped=Min("downtime_start")
        )
    )
    for row in rows:
        moments = [row[key] for key in ("created", "started", "stopped") if row[key]]
        starts[row["site_id"]] = min(moments)
    return starts


def _hours(start: datetime, end: datetime, ratio: float) -> float:
    return max((end - start).total_seconds(), 0) / 3600 * ratio


def observations(machines, start: datetime, end: datetime) -> Observations:
    tz = timezone.get_current_timezone()
    histories = _history_starts({machine.site_id for machine in machines})
    seen = Observations()
    yearly = []
    for machine in machines:
        floor = max(start, histories.get(machine.site_id, start))
        commissioned = (
            datetime.combine(machine.commissioning_date, time.min, tzinfo=tz)
            if machine.commissioning_date
            else None
        )
        begin = max(floor, commissioned) if commissioned else floor
        if begin >= end:
            continue
        hours_per_year = annual_hours(machine)
        ratio = hours_per_year / HOURS_PER_YEAR
        scope = Scope(site_ids=(machine.site_id,), start=begin, end=end, asset=machine)
        dates = sorted(failures(scope).values_list("occurred_at", flat=True))
        previous = commissioned if commissioned is not None and commissioned >= floor else None
        for moment in dates:
            if previous is not None:
                interval = _hours(previous, moment, ratio)
                if interval >= MIN_INTERVAL_HOURS:
                    seen.complete.append(interval)
            previous = moment
        suspension = _hours(dates[-1] if dates else begin, end, ratio)
        if suspension >= MIN_INTERVAL_HOURS:
            seen.suspensions.append(suspension)
        seen.failures += len(dates)
        seen.operating_hours += _hours(begin, end, ratio)
        seen.observed_from = min(begin, seen.observed_from) if seen.observed_from else begin
        seen.machines.append(machine.code)
        yearly.append(hours_per_year)
    seen.annual_hours = sum(yearly) / len(yearly) if yearly else 0.0
    return seen


def fit_mle(complete: list[float], suspensions: list[float]) -> tuple[float, float]:
    """β et η du maximum de vraisemblance avec suspensions (à droite)."""
    import numpy as np
    from scipy.optimize import brentq

    times = np.array([*complete, *suspensions], dtype=float)
    scale = float(times.max())
    units = times / scale  # temps ramenés à [0, 1] : pas de dépassement de capacité
    logs = np.log(np.array(complete, dtype=float) / scale).mean()
    log_units = np.log(units)

    def equation(beta: float) -> float:
        weights = units**beta
        return float((weights * log_units).sum() / weights.sum() - 1 / beta - logs)

    low, high = BETA_BOUNDS
    if equation(high) <= 0:
        raise BusinessRuleError(
            _("Les temps entre défaillances sont presque identiques : la loi n'est pas estimable."),
            code="weibull_degenerate",
        )
    beta = brentq(equation, low, high, xtol=1e-10)
    eta = scale * float((units**beta).sum() / len(complete)) ** (1 / beta)
    return float(beta), float(eta)


def plot_points(complete: list[float], suspensions: list[float]) -> list[tuple[float, float]]:
    """Points du papier de Weibull : (temps, F) des défaillances, rangs ajustés de Johnson et
    rangs médians de Bernard F = (O − 0,3) / (N + 0,4). À égalité, la panne avant la
    suspension."""
    items = sorted(
        [(t, True) for t in complete] + [(t, False) for t in suspensions],
        key=lambda item: (item[0], not item[1]),
    )
    total = len(items)
    order = 0.0
    points = []
    for position, (moment, failed) in enumerate(items, start=1):
        if not failed:
            continue
        order += (total + 1 - order) / (1 + total - position + 1)
        points.append((moment, (order - 0.3) / (total + 0.4)))
    return points


def _plot_xy(points):
    import numpy as np

    x = np.log([t for t, _ in points])
    y = np.log(-np.log(1 - np.array([f for _, f in points])))
    return x, y


def r_squared(points, beta: float, eta: float) -> float | None:
    """R² des points du papier de Weibull contre la droite y = β (ln t − ln η)."""
    x, y = _plot_xy(points)
    total = float(((y - y.mean()) ** 2).sum())
    if total == 0:
        return None
    residual = float(((y - beta * (x - math.log(eta))) ** 2).sum())
    return 1 - residual / total


def fit_rank_regression(
    complete: list[float], suspensions: list[float]
) -> tuple[float, float, float | None]:
    """β, η et R² de la régression de y = ln(−ln(1 − F)) sur ln t."""
    import numpy as np

    points = plot_points(complete, suspensions)
    x, y = _plot_xy(points)
    if len(set(x.tolist())) < 2:
        raise BusinessRuleError(
            _("Les temps entre défaillances sont presque identiques : la loi n'est pas estimable."),
            code="weibull_degenerate",
        )
    slope, intercept = np.polyfit(x, y, 1)
    beta = float(slope)
    eta = math.exp(-float(intercept) / beta)
    return beta, eta, r_squared(points, beta, eta)


def interpret(beta: float) -> str:
    if beta < INFANT_BELOW:
        return WeibullInterpretation.INFANT
    if beta <= WEAR_OUT_ABOVE:
        return WeibullInterpretation.RANDOM
    return WeibullInterpretation.WEAR_OUT


def recommended_hours(beta: float, eta: float, target: float) -> float:
    """Âge où la fiabilité R(t) = exp(−(t / η)^β) tombe à la fiabilité cible."""
    return eta * (-math.log(target)) ** (1 / beta)


def _period(period_start, period_end) -> tuple[datetime, datetime]:
    tz = timezone.get_current_timezone()
    now = timezone.now()
    end = (
        min(datetime.combine(period_end + timedelta(days=1), time.min, tzinfo=tz), now)
        if period_end
        else now
    )
    start = (
        datetime.combine(period_start, time.min, tzinfo=tz)
        if period_start
        else end - timedelta(days=round(DEFAULT_YEARS * 365.25))
    )
    if start >= end:
        raise BusinessRuleError(
            _("Le début de la période doit précéder sa fin."), code="weibull_period"
        )
    return start, end


def _machines(site, asset, asset_class) -> list[Asset]:
    if (asset is None) == (asset_class is None):
        raise BusinessRuleError(
            _("Choisis une machine ou un type de machine."), code="weibull_target"
        )
    if asset is not None:
        if asset.node_type != NodeType.MACHINE:
            raise BusinessRuleError(_("Choisis une machine."), code="weibull_target")
        return [asset]
    machines = list(
        Asset.objects.filter(site=site, node_type=NodeType.MACHINE, asset_class=asset_class)
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .order_by("code")
    )
    if not machines:
        raise BusinessRuleError(
            _("Aucune machine de ce type sur le site."), code="weibull_no_machine"
        )
    return machines


def analyse(
    *,
    user,
    site,
    asset=None,
    asset_class=None,
    period_start=None,
    period_end=None,
    method: str = WeibullMethod.MLE,
    target_reliability: float = 0.9,
) -> WeibullAnalysis:
    """Ajuste la loi, interprète β, recommande un intervalle et enregistre l'analyse."""
    low, high = TARGET_RANGE
    if not low <= target_reliability <= high:
        raise BusinessRuleError(
            _("La fiabilité cible doit être comprise entre 50 % et 99 %."),
            code="weibull_target_reliability",
        )
    start, end = _period(period_start, period_end)
    machines = _machines(site, asset, asset_class)
    seen = observations(machines, start, end)
    if len(seen.complete) < MIN_COMPLETE:
        raise BusinessRuleError(
            _(
                "Il faut au moins %(minimum)s temps entre défaillances ; %(count)s trouvé(s) "
                "sur la période."
            )
            % {"minimum": MIN_COMPLETE, "count": len(seen.complete)},
            code="weibull_too_few_failures",
            errors={"complete": [str(len(seen.complete))]},
        )
    points = plot_points(seen.complete, seen.suspensions)
    if method == WeibullMethod.RANK_REGRESSION:
        beta, eta, r2 = fit_rank_regression(seen.complete, seen.suspensions)
    else:
        beta, eta = fit_mle(seen.complete, seen.suspensions)
        r2 = r_squared(points, beta, eta)
    interpretation = interpret(beta)
    interval = (
        recommended_hours(beta, eta, target_reliability)
        if interpretation == WeibullInterpretation.WEAR_OUT
        else None
    )
    daily = seen.annual_hours / 365 if seen.annual_hours else None
    tz = timezone.get_current_timezone()
    return WeibullAnalysis.objects.create(
        organisation_id=site.organisation_id,
        site=site,
        asset=asset,
        asset_class=asset_class,
        period_start=timezone.localtime(start, tz).date(),
        period_end=timezone.localtime(end, tz).date(),
        observed_from=timezone.localtime(seen.observed_from, tz).date(),
        method=method,
        failure_count=len(seen.complete),
        suspension_count=len(seen.suspensions),
        beta=round(beta, 4),
        eta_hours=round(eta, 2),
        r_squared=round(r2, 4) if r2 is not None else None,
        target_reliability=target_reliability,
        recommended_interval_hours=round(interval, 1) if interval is not None else None,
        interval_days=round(interval / daily, 1) if interval is not None and daily else None,
        interpretation=interpretation,
        mtbf_hours=round(eta * math.gamma(1 + 1 / beta), 1),
        observed_mtbf_hours=(
            round(seen.operating_hours / seen.failures, 1) if seen.failures else None
        ),
        data={
            "points": [{"t": round(t, 1), "f": round(f, 5)} for t, f in points],
            "complete": [round(t, 1) for t in seen.complete],
            "suspensions": [round(t, 1) for t in seen.suspensions],
            "machines": seen.machines,
            "annual_hours": round(seen.annual_hours, 1),
            "few_failures": len(seen.complete) < FEW_FAILURES,
        },
        created_by=user,
    )
