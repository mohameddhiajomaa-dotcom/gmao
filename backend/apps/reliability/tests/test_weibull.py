"""Lot 29.2 (E85) : loi de Weibull sur les temps entre défaillances, intervalle recommandé."""

import math
from datetime import timedelta

import numpy as np
import pytest
from django.utils import timezone

from apps.assets.models import Asset
from apps.assets.services import assets
from apps.common.exceptions import BusinessRuleError
from apps.reliability.models import WeibullAnalysis
from apps.reliability.services import weibull
from apps.work.models import BaseState, FailureCode, WorkOrder

pytestmark = pytest.mark.django_db
HOURS = 24 * 1760 / 8760  # heures de fonctionnement par jour calendaire (un poste par défaut)


def ago(days):
    return timezone.now() - timedelta(days=days)


def failure(make_wo, org, days_ago, asset=None):
    """Défaillance au sens des indicateurs : correctif clôturé avec codes, daté par l'arrêt."""
    wo = make_wo(**({"asset": asset} if asset is not None else {}))
    WorkOrder.objects.filter(pk=wo.pk).update(
        base_state=BaseState.CLOSED,
        failure_class=FailureCode.objects.get(organisation=org, code="MEC"),
        downtime_start=ago(days_ago),
    )
    return wo


def history_from(make_wo, days_ago, asset=None):
    """Premier OT du site il y a `days_ago` jours (début de l'historique enregistré)."""
    wo = make_wo(**({"asset": asset} if asset is not None else {}))
    WorkOrder.objects.filter(pk=wo.pk).update(created_at=ago(days_ago))


def commissioned(asset, days_ago):
    Asset.objects.filter(pk=asset.pk).update(commissioning_date=ago(days_ago).date())
    asset.refresh_from_db()


def five_years():
    return ago(5 * 365), timezone.now()


def test_mle_recovers_known_parameters():
    sample = 1000 * np.random.default_rng(29).weibull(2.0, 300)
    beta, eta = weibull.fit_mle(list(sample), [])
    assert beta == pytest.approx(2.0, rel=0.1)
    assert eta == pytest.approx(1000, rel=0.1)


def test_mle_with_suspensions_matches_scipy():
    from scipy import stats

    rng = np.random.default_rng(7)
    times = 500 * rng.weibull(1.6, 40)
    complete = [float(t) for t in times if t < 600]
    suspensions = [600.0] * (len(times) - len(complete)) + [150.0, 320.0]
    beta, eta = weibull.fit_mle(complete, suspensions)
    data = stats.CensoredData(uncensored=complete, right=suspensions)
    shape, _loc, scale = stats.weibull_min.fit(data, floc=0)
    assert beta == pytest.approx(shape, rel=1e-3)
    assert eta == pytest.approx(scale, rel=1e-3)


def test_rank_regression_uses_johnson_adjusted_ranks():
    points = weibull.plot_points([100, 300, 500], [200, 400])
    assert [t for t, _ in points] == [100, 300, 500]
    # Rangs ajustés 1 ; 2,25 ; 4,125 → rangs médians de Bernard (O − 0,3) / (N + 0,4).
    assert [f for _, f in points] == pytest.approx([0.7 / 5.4, 1.95 / 5.4, 3.825 / 5.4])
    beta, eta, r2 = weibull.fit_rank_regression([100, 300, 500], [200, 400])
    assert beta > 0 and eta > 0 and 0 < r2 <= 1


def test_observation_start_is_clamped_to_site_history(machine, make_wo, org):
    commissioned(machine, 11 * 365)  # en service bien avant le début de l'historique
    history_from(make_wo, 540)
    failure(make_wo, org, 400)
    failure(make_wo, org, 200)
    seen = weibull.observations([machine], *five_years())
    # 540 j → 400 j : la panne précédente est inconnue, l'intervalle n'est pas compté.
    assert seen.complete == pytest.approx([200 * HOURS], rel=1e-3)
    assert seen.suspensions == pytest.approx([200 * HOURS], rel=1e-3)
    assert abs((seen.observed_from - ago(540)).total_seconds()) < 60
    assert seen.failures == 2
    assert seen.operating_hours == pytest.approx(540 * HOURS, rel=1e-3)


def test_first_interval_counts_only_when_commissioned_after_history_start(machine, make_wo, org):
    history_from(make_wo, 540)
    commissioned(machine, 300)
    failure(make_wo, org, 200)
    failure(make_wo, org, 100)
    seen = weibull.observations([machine], *five_years())
    assert seen.complete == pytest.approx([100 * HOURS, 100 * HOURS], rel=1e-2)
    assert seen.suspensions == pytest.approx([100 * HOURS], rel=1e-3)


def test_machine_without_failure_adds_one_suspension(other_machine):
    commissioned(other_machine, 100)  # site sans aucun OT : la période et la mise en service
    seen = weibull.observations([other_machine], *five_years())
    assert seen.complete == []
    assert seen.suspensions == pytest.approx([100 * HOURS], rel=1e-2)


def test_operating_hours_follow_annual_hours(machine, make_wo, org):
    Asset.objects.filter(pk=machine.pk).update(annual_operating_hours=4380)
    machine.refresh_from_db()
    history_from(make_wo, 300)
    failure(make_wo, org, 200)
    failure(make_wo, org, 100)
    seen = weibull.observations([machine], *five_years())
    assert seen.complete == pytest.approx([100 * 12], rel=1e-3)  # 4 380 h / an = 12 h / jour
    assert seen.annual_hours == 4380


def test_three_complete_times_are_required(machine, make_wo, org, manager_user):
    history_from(make_wo, 400)
    for days in (300, 200, 100):
        failure(make_wo, org, days)
    with pytest.raises(BusinessRuleError) as error:
        weibull.analyse(user=manager_user, site=machine.site, asset=machine)
    assert error.value.code == "weibull_too_few_failures"
    assert "2" in error.value.message


def test_interpretation_bands_and_recommended_interval():
    assert [weibull.interpret(beta) for beta in (0.5, 0.89, 0.9, 1.2, 1.21, 3)] == [
        "INFANT",
        "INFANT",
        "RANDOM",
        "RANDOM",
        "WEAR_OUT",
        "WEAR_OUT",
    ]
    assert weibull.recommended_hours(2.5, 1000, 0.9) == pytest.approx(
        1000 * (-math.log(0.9)) ** (1 / 2.5)
    )


def test_wear_out_analysis_is_saved_with_its_interval(machine, make_wo, org, manager_user):
    history_from(make_wo, 900)
    day = 880
    for gap in (95, 105, 100, 98, 102, 100, 97, 103):  # usure : intervalles réguliers
        day -= gap
        failure(make_wo, org, day)
    analysis = weibull.analyse(user=manager_user, site=machine.site, asset=machine)
    assert isinstance(analysis, WeibullAnalysis)
    assert analysis.interpretation == "WEAR_OUT"
    assert analysis.failure_count == 7
    assert analysis.suspension_count == 1
    assert analysis.beta > 5
    expected = analysis.eta_hours * (-math.log(0.9)) ** (1 / analysis.beta)
    assert analysis.recommended_interval_hours == pytest.approx(expected, rel=1e-3)
    assert analysis.interval_days == pytest.approx(expected / HOURS, rel=1e-3)
    assert analysis.mtbf_hours == pytest.approx(
        analysis.eta_hours * math.gamma(1 + 1 / analysis.beta), rel=1e-3
    )
    assert analysis.observed_mtbf_hours == pytest.approx(900 * HOURS / 8, rel=1e-2)
    assert len(analysis.data["points"]) == 7
    assert analysis.created_by == manager_user


def test_random_failures_have_no_interval(machine, make_wo, org, manager_user):
    history_from(make_wo, 700)
    day = 690
    for gap in (5, 200, 12, 260, 3, 150):  # très dispersés : β ≤ 1,2
        day -= gap
        failure(make_wo, org, day)
    analysis = weibull.analyse(user=manager_user, site=machine.site, asset=machine)
    assert analysis.interpretation in ("INFANT", "RANDOM")
    assert analysis.recommended_interval_hours is None
    assert analysis.interval_days is None


def test_near_identical_times_do_not_crash():
    with pytest.raises(BusinessRuleError) as error:
        weibull.fit_mle([100.0, 100.0, 100.0], [])
    assert error.value.code == "weibull_degenerate"
    beta, _eta = weibull.fit_mle([100.0, 100.5, 99.5], [])
    assert math.isfinite(beta)


def test_type_analysis_pools_its_machines_on_the_site(
    machine, other_machine, press, line, make_wo, org, manager_user
):
    twin = assets.create_asset(
        site=machine.site,
        node_type="MACHINE",
        location=line,
        asset_class=press,
        code="PR-401",
        name="Presse 400 t (2)",
    )
    history_from(make_wo, 500)
    for days in (400, 300, 200):
        failure(make_wo, org, days)
    for days in (350, 150):
        failure(make_wo, org, days, asset=twin)
    failure(make_wo, org, 100, asset=other_machine)  # autre site : hors analyse
    analysis = weibull.analyse(user=manager_user, site=machine.site, asset_class=press)
    assert analysis.asset is None and analysis.asset_class == press
    assert analysis.failure_count == 3  # 2 intervalles sur PR-400, 1 sur PR-401
    assert analysis.suspension_count == 2
    assert sorted(analysis.data["machines"]) == ["PR-400", "PR-401"]


def test_type_without_machine_on_the_site(press, other_site, manager_user):
    with pytest.raises(BusinessRuleError) as error:
        weibull.analyse(user=manager_user, site=other_site, asset_class=press)
    assert error.value.code == "weibull_no_machine"
