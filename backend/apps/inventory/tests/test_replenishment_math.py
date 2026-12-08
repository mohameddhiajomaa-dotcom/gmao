"""Calculs du réapprovisionnement (lot 11.3, tâche 1) : jeux connus (D19)."""

import math

from apps.inventory.services import replenishment as r

SETTINGS = r.DEFAULT_SETTINGS


def _propose(**overrides):
    values = {
        "policy": "REORDER_POINT",
        "daily": None,
        "daily_mean": None,
        "lead_days": 21,
        "period_days": 30,
        "service_level": 0.99,
        "strategic": False,
        "unit_cost": 10.0,
        "settings": SETTINGS,
    }
    values.update(overrides)
    return r.propose(**values)


def test_z_by_service_level():
    assert round(r.z_for(0.99), 3) == 2.326
    assert round(r.z_for(0.95), 3) == 1.645
    assert round(r.z_for(0.90), 3) == 1.282


def test_demand_stats_count_every_day_with_zeros():
    mean, sigma = r.demand_stats([0, 2, 0, 2])
    assert mean == 1
    assert sigma == 1
    assert r.demand_stats([]) == (0.0, 0.0)


def test_reorder_point_case_of_the_conception():
    z = r.z_for(0.99)
    safety = r.safety_stock(z, 0.6, 21)
    assert r.ceil(safety) == 7
    assert r.ceil(r.reorder_point(0.8, 21, safety)) == 24
    result = _propose(daily_mean=0.8, sigma=0.6)
    assert result["model"] == "NORMAL"
    assert (result["safety_stock"], result["reorder_point"]) == (7, 24)


def test_poisson_for_low_rotation():
    assert r.poisson_threshold(0.1 * 21, 0.95) == 5
    result = _propose(daily_mean=0.1, sigma=0.3, service_level=0.95)
    assert result["model"] == "POISSON"
    assert result["reorder_point"] == 5
    assert result["safety_stock"] == 3  # 5 − 2,1 arrondi à l'unité supérieure


def test_poisson_without_demand_is_zero():
    assert r.poisson_threshold(0, 0.99) == 0
    result = _propose(daily=[0] * 365)
    assert (result["safety_stock"], result["reorder_point"]) == (0, 0)
    assert result["eoq"] is None


def test_strategic_item_keeps_one_in_safety_stock():
    result = _propose(daily=[0] * 365, strategic=True)
    assert result["safety_stock"] == 1
    assert result["reorder_point"] == 1


def test_calendar_order_up_to_level():
    z = r.z_for(0.95)
    safety = r.safety_stock(z, 0.6, 51)
    assert math.isclose(safety, 7.05, abs_tol=0.01)
    assert math.isclose(r.order_up_to(0.8, 30, 21, safety), 47.85, abs_tol=0.01)
    result = _propose(policy="CALENDAR", daily_mean=0.8, sigma=0.6, service_level=0.95)
    assert (result["safety_stock"], result["order_up_to"]) == (8, 48)
    assert result["reorder_point"] is None
    assert result["max_qty"] == 48
    assert result["period_days"] == 30


def test_eoq():
    assert round(r.eoq(120, 50, 5), 2) == 48.99
    assert r.eoq(0, 50, 5) is None
    assert r.eoq(120, 50, 0) is None


def test_reorder_point_max_is_the_point_plus_the_eoq():
    # D = 0,8 × 365 = 292 ; H = 20 % × 10 = 2 ; Q* = √(2 × 292 × 50 / 2) ≈ 120,8
    result = _propose(daily_mean=0.8, sigma=0.6)
    assert round(result["eoq"], 1) == 120.8
    assert result["max_qty"] == 24 + 121


def test_just_in_time_and_on_demand_keep_no_safety_stock():
    for policy in ("JUST_IN_TIME", "ON_DEMAND"):
        result = _propose(policy=policy, daily_mean=0.8, sigma=0.6)
        assert result["safety_stock"] == 0
        assert result["reorder_point"] is None and result["order_up_to"] is None
        assert (
            _propose(policy=policy, daily_mean=0.8, sigma=0.6, strategic=True)["safety_stock"] == 1
        )


def test_explanation_reads_in_plain_words():
    text = _propose(daily_mean=0.8, sigma=0.6)["explanation"]
    assert "z = 2,33" in text
    assert "21 j" in text
    assert "99 %" in text
    assert "24" in text
