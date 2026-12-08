"""Lot 25.1 (E80) : analyses de stock (SPEC 10.7, 02 § 18) — valeur, rotation, taux de service,
ruptures, ABC × criticité (classe du lot 11.1), stock dormant, pièces à revoir."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.inventory.models import Item, ItemClassification
from apps.inventory.services import analyses, stock

pytestmark = pytest.mark.django_db


def ago(days):
    return timezone.now() - timedelta(days=days)


def out(item, store, qty, order, days):
    return stock.issue(
        item,
        store,
        Decimal(qty),
        user=None,
        work_order=order,
        asset=order.asset,
        performed_at=ago(days),
    )


def test_value_at_a_moment_and_rotation(site, store, motor, make_wo):
    stock.receive(motor, store, Decimal(10), Decimal(100), user=None, performed_at=ago(400))
    out(motor, store, 6, make_wo(), 75)
    assert analyses.value_at([site.pk], ago(100)) == Decimal("1000.000")
    assert analyses.value_at([site.pk], ago(10)) == Decimal("400.000")
    result = analyses.rotation([site.pk])
    assert result["issued_value"] == Decimal("600.000")
    assert Decimal(400) < result["average_value"] < Decimal(1000)
    assert result["rate"] == (result["issued_value"] / result["average_value"]).quantize(
        Decimal("0.01")
    )


def test_service_rate_counts_stockouts_and_their_resolution(site, store, motor, make_item, make_wo):
    bearing = make_item("Roulement 6205", criticality="VITAL")
    stock.receive(motor, store, Decimal(10), Decimal(100), user=None, performed_at=ago(300))
    out(motor, store, 2, make_wo(), 200)
    out(motor, store, 3, make_wo(), 30)
    stock.receive(bearing, store, Decimal(2), Decimal(50), user=None, performed_at=ago(100))
    order = make_wo(title="Palier")
    first = out(bearing, store, 3, order, 20)
    assert first.stockout is not None
    stock.receive(bearing, store, Decimal(5), Decimal(50), user=None, performed_at=ago(10))
    out(bearing, store, 1, order, 5)
    result = analyses.service_rate([site.pk], start=ago(365), end=timezone.now())
    assert (result["served"], result["stockouts"], result["requested"]) == (2, 1, 3)
    assert result["rate"] == Decimal("0.667")
    by = {row["criticality"]: row for row in result["by_criticality"]}
    assert by["STANDARD"]["rate"] == Decimal("1.000") and by["VITAL"]["rate"] == Decimal("0.000")
    assert by["VITAL"]["target"] == Decimal("0.990")
    rows = analyses.stockouts([site.pk], start=ago(365), end=timezone.now())
    assert [(row["item_code"], row["served_later"]) for row in rows] == [(bearing.code, True)]


def test_dormant_obsolete_and_abc(site, store, motor, make_item, make_wo):
    belt = make_item("Courroie SPA 1250")
    stock.receive(belt, store, Decimal(4), Decimal(20), user=None, performed_at=ago(500))
    stock.receive(belt, store, Decimal(1), Decimal(20), user=None, performed_at=ago(10))
    stock.receive(motor, store, Decimal(3), Decimal(100), user=None, performed_at=ago(400))
    out(motor, store, 1, make_wo(), 40)
    dormant = analyses.dormant([site.pk], months=12)
    assert [(row["item_code"], row["value"]) for row in dormant] == [
        (belt.code, Decimal("100.000"))
    ]
    Item.objects.filter(pk=belt.pk).update(
        review_status="TO_REVIEW", review_reason="Machine réformée"
    )
    assert [row["item_code"] for row in analyses.obsolete([site.pk])] == [belt.code]
    ItemClassification.objects.create(
        item=motor, importance="A", xyz="X", fsn="S", segment="AXS", computed_at=timezone.now()
    )
    cells = {
        (row["importance"], row["criticality"]): row for row in analyses.abc_criticality([site.pk])
    }
    assert cells[("A", "STANDARD")]["items"] == 1
    assert cells[("A", "STANDARD")]["value"] == Decimal("200.000")
    assert cells[("-", "STANDARD")]["items"] == 1  # courroie non classée


def test_endpoint(api_client, make_member, site, store, motor):
    stock.receive(motor, store, Decimal(2), Decimal(100), user=None)
    api_client.force_authenticate(make_member("storekeeper", site))
    response = api_client.get(f"/api/v1/stock-analyses/?site={site.pk}&months=12")
    assert response.status_code == 200, response.data
    assert response.data["value"] == "200.000"
    assert {"rotation", "service", "stockouts", "abc", "dormant", "obsolete"} <= set(response.data)
    api_client.force_authenticate(make_member("requester", site))
    assert api_client.get(f"/api/v1/stock-analyses/?site={site.pk}").status_code == 403
