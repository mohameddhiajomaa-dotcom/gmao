"""Cartes de l'accueil filtrées, titres calculés, valeurs possibles (E43, tâche 2)."""

from datetime import timedelta

import pytest
from django.utils import timezone

from apps.analytics.services import filters, reliability
from apps.analytics.services.filters import WidgetFilters
from apps.analytics.services.scope import Scope
from apps.assets.models import Asset
from apps.assets.services import classes
from apps.work.models import WorkOrder

from .conftest import TZ, at

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/"


def get(api_client, user, code, **params):
    api_client.force_authenticate(user)
    return api_client.get(f"{URL}{code}/", params)


def labels(body):
    return {row["label"]: row["value"] for row in body["values"]}


@pytest.fixture
def ovens(org):
    return classes.create_class(organisation=org, kind="MACHINE_FAMILY", code="FOU", name="Four")


@pytest.fixture
def oven(make_machine, ovens):
    machine = make_machine("F1")
    Asset.objects.filter(pk=machine.pk).update(asset_class=ovens)
    machine.refresh_from_db()
    return machine


def _days_ago(days, hour=8):
    moment = timezone.now().astimezone(TZ) - timedelta(days=days)
    return moment.replace(hour=hour, minute=0, second=0, microsecond=0)


def _month_day(months_back, day=5):
    """Le `day` du mois situé `months_back` mois avant le mois en cours, à 8 h."""
    today = timezone.now().astimezone(TZ).date()
    index = today.year * 12 + today.month - 1 - months_back
    return at(index // 12, index % 12 + 1, day, 8)


def test_unfiltered_cards_are_unchanged(api_client, admin, machine):
    body = get(api_client, admin, "site_kpis").json()
    assert body["title"] == "Indicateurs du site"
    assert [row["key"] for row in body["values"]] == [
        "availability_month",
        "availability_12m",
        "mtbf_month",
        "mtbf_12m",
        "mttr_month",
        "mttr_12m",
        "production_loss_month",
    ]
    costs = get(api_client, admin, "month_costs").json()
    assert costs["title"] == "Coûts du mois"
    assert "Total du mois" in labels(costs)


def test_site_kpis_on_a_period_and_family(
    api_client, admin, site, family, machine, oven, make_work_order
):
    start = _days_ago(10)
    make_work_order(machine, downtime=(start, start + timedelta(hours=3)))
    make_work_order(oven, downtime=(start, start + timedelta(hours=5)))
    response = get(api_client, admin, "site_kpis", family=str(family.pk), period="last_3_months")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["title"] == "Indicateurs — Presse · 3 derniers mois"
    shown = labels(body)
    assert {
        "Disponibilité (3 derniers mois)",
        "Disponibilité (période précédente)",
        "MTBF (3 derniers mois)",
        "MTTR (3 derniers mois)",
    } <= set(shown)
    chosen = WidgetFilters(families=(family.pk,), period="last_3_months")
    begin, end = filters.bounds(chosen, tz=TZ, now=timezone.now())
    expected = reliability.metrics(
        Scope(
            site_ids=(site.pk,),
            start=begin,
            end=end,
            tz=TZ,
            machine_keys=filters.machine_keys(chosen),
        )
    )
    assert body["total"] == expected["failures"] == 1
    assert shown["MTTR (3 derniers mois)"] == pytest.approx(float(expected["mttr_hours"]))


def test_month_costs_previous_period(api_client, admin, machine, make_work_order):
    make_work_order(machine, costs={"labor": "100"}, started=_month_day(1))
    make_work_order(machine, costs={"labor": "40"}, started=_month_day(2))
    body = get(api_client, admin, "month_costs", period="last_month").json()
    assert body["title"] == "Coûts — mois précédent"
    shown = labels(body)
    assert shown["Total (mois précédent)"] == pytest.approx(100)
    assert shown["Total (période précédente)"] == pytest.approx(40)


def test_lists_follow_site_and_machine(api_client, admin, machine, oven, make_work_order):
    late = []
    for target in (machine, oven):
        work_order = make_work_order(target, state="IN_PROGRESS")
        WorkOrder.objects.filter(pk=work_order.pk).update(due_date=_days_ago(3))
        late.append(work_order)
    assert get(api_client, admin, "overdue_work_orders").json()["total"] == 2
    body = get(api_client, admin, "overdue_work_orders", machine=str(machine.pk)).json()
    assert body["total"] == 1
    assert [item["code"] for item in body["items"]] == [late[0].code]
    assert body["title"] == "OT en retard — M1"


def test_personal_card_refuses_filters(api_client, make_member, make_employee, site):
    user = make_member("technician", site)
    make_employee("M0001", "Amine", "Mansour", user=user)
    response = get(api_client, user, "my_work_orders", site=str(site.pk))
    assert response.status_code == 400
    assert get(api_client, user, "my_work_orders").status_code == 200


def test_forged_site_is_refused(api_client, make_member, site, other_site):
    technician = make_member("technician", site)
    response = get(api_client, technician, "overdue_work_orders", site=str(other_site.pk))
    assert response.status_code == 400
    assert "items" not in response.json()
    response = get(api_client, technician, "site_kpis", period="decade")
    assert response.status_code == 400


def test_filter_options_of_a_card(api_client, make_member, site, other_site, machine):
    technician = make_member("technician", site)
    api_client.force_authenticate(technician)
    response = api_client.get(f"{URL}top_machines/filter-options/")
    assert response.status_code == 200, response.json()
    body = response.json()
    assert body["fields"] == ["site", "family", "period"]
    assert body["machines"] == []
    assert [row["id"] for row in body["sites"]] == [str(site.pk)]
    assert [row["code"] for row in body["periods"]] == list(filters.PERIODS)
    parts = api_client.get(f"{URL}parts_to_prepare/filter-options/")
    assert parts.status_code in (200, 403)
    if parts.status_code == 200:
        assert parts.json()["fields"] == ["site", "machine"]
