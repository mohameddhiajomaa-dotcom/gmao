from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.purchasing.models import PriceHistory, SupplierItem
from apps.purchasing.services import conditions

pytestmark = pytest.mark.django_db
D = Decimal


def condition(item, supplier, price="18.5", rank=1, **fields):
    return conditions.save_supplier_item(
        SupplierItem(
            item=item, supplier=supplier, unit_price=D(price), preference_rank=rank, **fields
        ),
        user=None,
    )


def test_defaults_come_from_the_supplier(bearing, importer):
    row = condition(bearing, importer, "4.2")
    assert (row.currency, row.lead_time_days) == ("EUR", 22)
    assert row.purchase_unit == bearing.stock_unit


def test_only_one_main_supplier(bearing, local, importer):
    first = condition(bearing, local)
    second = condition(bearing, importer, "4.2", rank=1)
    first.refresh_from_db()
    assert (first.preference_rank, second.preference_rank) == (2, 1)
    assert conditions.main_supplier(bearing) == second


def test_a_price_change_is_recorded(bearing, local):
    row = condition(bearing, local, "18.5")
    row.unit_price = D("19.2")
    conditions.save_supplier_item(row, user=None)
    row.supplier_reference = "SR-6205"
    conditions.save_supplier_item(row, user=None)
    prices = list(
        PriceHistory.objects.filter(supplier_item=row).values_list("unit_price", flat=True)
    )
    assert prices == [D("18.5000"), D("19.2000")]


def test_negative_price_refused(bearing, local):
    with pytest.raises(ValidationError) as error:
        condition(bearing, local, "-1")
    assert "unit_price" in error.value.message_dict


def test_the_buyer_writes_the_storekeeper_reads(api_client, buyer, storekeeper, bearing, local):
    api_client.force_authenticate(buyer)
    response = api_client.post(
        "/api/v1/supplier-items/",
        {
            "item": str(bearing.pk),
            "supplier": str(local.pk),
            "unit_price": "18.5",
            "preference_rank": 1,
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    body = response.json()
    assert (body["currency"], body["is_main"], body["supplier_name"]) == (
        "TND",
        True,
        "Sotu Roulements",
    )
    api_client.force_authenticate(storekeeper)
    assert api_client.get("/api/v1/supplier-items/", {"item": str(bearing.pk)}).json()["count"] == 1
    response = api_client.post(
        "/api/v1/supplier-items/",
        {"item": str(bearing.pk), "supplier": str(local.pk), "unit_price": "1"},
        format="json",
    )
    assert response.status_code == 403


def test_price_history_in_date_order(api_client, buyer, bearing, local):
    row = condition(bearing, local, "18.5")
    row.unit_price = D("19.2")
    conditions.save_supplier_item(row, user=None)
    api_client.force_authenticate(buyer)
    rows = api_client.get(f"/api/v1/supplier-items/{row.pk}/price-history/").json()
    assert [r["unit_price"] for r in rows] == ["18.5000", "19.2000"]
