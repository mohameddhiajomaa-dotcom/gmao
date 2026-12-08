from datetime import date

import pytest

from apps.analytics.services import costs
from apps.analytics.services.scope import Scope

from .conftest import JANUARY, at

pytestmark = pytest.mark.django_db


def january(*sites, **fields):
    return Scope(
        site_ids=tuple(site.pk for site in sites), start=JANUARY[0], end=JANUARY[1], **fields
    )


@pytest.fixture
def plant(site, other_site, line, line2, machine, component, make_machine, make_work_order):
    """L1 : M1 (composant C1) et M2 ; L2 : M3 ; un OT posé sur L1 ; un autre site."""
    second = make_machine("M2")
    third = make_machine("M3", location=line2)
    elsewhere = make_machine("S1", site=other_site, location=None)
    make_work_order(component, costs={"labor": "100"})
    make_work_order(machine, costs={"labor": "120", "parts": "60", "services": "20"})
    make_work_order(second, costs={"parts": "50"})
    make_work_order(third, costs={"services": "70"})
    make_work_order(location=line, category="IMPROVEMENT", costs={"labor": "30"})
    make_work_order(elsewhere, costs={"labor": "999"})
    return {"M2": second, "M3": third}


def test_rule_03_component_alone(site, component, plant):
    assert costs.totals(january(site, asset=component, include_components=False))["total"] == 100


def test_rule_03_machine_includes_components(site, machine, plant):
    totals = costs.totals(january(site, asset=machine))
    assert totals["total"] == 300
    assert (totals["labor"], totals["parts"], totals["services"]) == (220, 60, 20)
    assert totals["work_orders"] == 2


def test_rule_03_line_rolls_up_machines_and_location_orders(site, line, plant):
    assert costs.totals(january(site, location=line))["total"] == 380


def test_rule_03_site_rolls_up_everything(site, plant):
    assert costs.totals(january(site))["total"] == 450


def test_rule_03_counted_once(site, plant):
    rows = costs.breakdown(january(site), by="line")
    assert [(row["code"], row["total"]) for row in rows] == [("L1", 380), ("L2", 70)]
    assert sum(row["total"] for row in rows) == costs.totals(january(site))["total"]


def test_breakdown_by_machine(site, plant):
    rows = costs.breakdown(january(site), by="machine")
    assert [(row["code"], row["total"]) for row in rows] == [("M1", 300), ("M3", 70), ("M2", 50)]


def test_breakdown_without_line(site, make_machine, make_work_order):
    loose = make_machine("M5", location=None)
    make_work_order(loose, costs={"labor": "10"})
    rows = costs.breakdown(january(site), by="line")
    assert rows == [
        {
            "id": None,
            "code": "",
            "name": "Hors ligne",
            "total": 10,
            "production_loss": 0,
            "work_orders": 1,
        }
    ]


def test_month_of_a_work_order(site, machine, make_work_order):
    make_work_order(
        machine, started=at(2026, 1, 20, 8), ended=at(2026, 2, 3, 8), costs={"labor": "80"}
    )
    scope = Scope(site_ids=(site.pk,), start=at(2026, 1, 1), end=at(2026, 4, 1))
    months = {row["month"]: row["total"] for row in costs.by_month(scope)}
    assert months == {date(2026, 1, 1): 0, date(2026, 2, 1): 80, date(2026, 3, 1): 0}


def test_cancelled_work_order_counts(site, machine, make_work_order):
    make_work_order(machine, state="CANCELLED", started=at(2026, 1, 10, 8), costs={"labor": "40"})
    assert costs.totals(january(site))["total"] == 40


def test_draft_ignored(site, machine, make_work_order):
    make_work_order(machine, state="DRAFT", created=at(2026, 1, 10), costs={"parts": "40"})
    assert costs.totals(january(site))["total"] == 0


def test_production_loss_kept_apart(site, machine, make_work_order):
    make_work_order(
        machine,
        downtime=(at(2026, 1, 5, 8), at(2026, 1, 5, 13)),
        costs={"labor": "100", "loss": "500"},
    )
    totals = costs.totals(january(site))
    assert totals["total"] == 100
    assert totals["production_loss"] == 500
    january_row = costs.by_month(january(site))[0]
    assert (january_row["total"], january_row["production_loss"]) == (100, 500)


def test_by_month_has_every_month(site, machine):
    scope = Scope(site_ids=(site.pk,), start=at(2026, 1, 1), end=at(2026, 4, 1))
    rows = costs.by_month(scope)
    assert [row["month"] for row in rows] == [date(2026, 1, 1), date(2026, 2, 1), date(2026, 3, 1)]
    assert all(row["total"] == 0 for row in rows)


def test_replacement_ratio(machine, component, make_machine, make_work_order):
    make_work_order(machine, costs={"labor": "200"})
    make_work_order(component, costs={"parts": "100"})
    make_work_order(machine, started=at(2025, 3, 1, 8), costs={"labor": "5000"})  # > 12 mois
    assert costs.replacement_ratio(machine, now=at(2026, 6, 1)) == 0.1
    assert costs.replacement_ratio(make_machine("M6"), now=at(2026, 6, 1)) is None
