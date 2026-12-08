"""API des inventaires (lot 11.2) : comptage à l'aveugle, validation par le responsable."""

from decimal import Decimal

import pytest

from apps.inventory.models import ItemClassification, StockCount
from apps.inventory.services import categories, counts, items, stock

pytestmark = pytest.mark.django_db
D = Decimal
URL = "/api/v1/stock-counts/"
BLIND = ("expected_qty", "variance", "variance_value")


@pytest.fixture
def storekeeper(make_member, site):
    return make_member("storekeeper", site)


@pytest.fixture
def manager(make_member, site):
    return make_member("maintenance_manager", site)


@pytest.fixture
def misc(org, mechanical):
    return categories.create_category(
        organisation=org, parent=mechanical, code="DIV", name="Divers"
    )


@pytest.fixture
def make_item(org, misc, pce):
    def make(name, qty=10, warehouse=None, category=None):
        item = items.create_item(
            organisation=org, category=category or misc, stock_unit=pce, name=name
        )
        if warehouse is not None:
            stock.receive(item, warehouse, D(qty), D("2"), user=None)
        return item

    return make


@pytest.fixture
def count(admin, make_item, store):
    item = make_item("Dix", warehouse=store)
    return counts.create_count(
        store, user=admin, mode="ON_DEMAND", selection={"items": [str(item.pk)]}
    )


def as_user(api_client, user):
    api_client.force_authenticate(user)
    return api_client


def test_storekeeper_counts_blind(api_client, storekeeper, count):
    client = as_user(api_client, storekeeper)
    line = count.lines.get()
    response = client.post(f"{URL}{count.pk}/lines/{line.pk}/count/", {"counted_qty": "8"})
    assert response.status_code == 200, response.data
    assert response.data["counted_qty"] == "8.000"
    for field in BLIND:
        assert response.data[field] is None
    detail = client.get(f"{URL}{count.pk}/").data
    assert detail["status"] == "IN_PROGRESS"
    for field in BLIND:
        assert detail["lines"][0][field] is None
    row = client.get(URL).data["results"][0]
    assert (row["lines_count"], row["counted_lines"]) == (1, 1)
    assert row["variance_lines"] is None and row["variance_value"] is None
    assert client.post(f"{URL}{count.pk}/finish/").status_code == 200


def test_manager_sees_variances_and_validates(api_client, admin, manager, count, store):
    line = count.lines.get()
    counts.record(line, counted_qty=D(8), user=admin)
    counts.finish(count, user=admin)
    client = as_user(api_client, manager)
    detail = client.get(f"{URL}{count.pk}/").data
    assert (detail["lines"][0]["expected_qty"], detail["lines"][0]["variance"]) == (
        "10.000",
        "-2.000",
    )
    row = client.get(URL).data["results"][0]
    assert (row["variance_lines"], row["variance_value"]) == (1, "-4.000")
    assert (
        client.post(f"{URL}{count.pk}/lines/{line.pk}/count/", {"counted_qty": "9"}).status_code
        == 403
    )
    response = client.post(f"{URL}{count.pk}/validate/", {"comment": "Vu"}, format="json")
    assert response.status_code == 200, response.data
    assert response.data["status"] == "VALIDATED"
    assert response.data["lines"][0]["adjustment"] is not None
    assert stock.line_for(line.item_stock.item, store).qty_on_hand == 8


def test_storekeeper_cannot_validate(api_client, admin, storekeeper, count):
    line = count.lines.get()
    counts.record(line, counted_qty=D(8), user=admin)
    counts.finish(count, user=admin)
    client = as_user(api_client, storekeeper)
    assert client.post(f"{URL}{count.pk}/validate/").status_code == 403
    assert client.post(f"{URL}{count.pk}/lines/{line.pk}/recount/").status_code == 403
    count.refresh_from_db()
    assert count.status == "COUNTED"


def test_recount_resets_the_line(api_client, admin, manager, count):
    line = count.lines.get()
    counts.record(line, counted_qty=D(8), user=admin)
    counts.finish(count, user=admin)
    response = as_user(api_client, manager).post(f"{URL}{count.pk}/lines/{line.pk}/recount/")
    assert response.status_code == 200, response.data
    assert response.data["status"] == "IN_PROGRESS"
    assert response.data["lines"][0]["counted_qty"] is None


def test_preview_counts_lines_without_creating(api_client, storekeeper, make_item, store, misc):
    for index in range(3):
        make_item(f"Article {index}", warehouse=store)
    body = {
        "warehouse": str(store.pk),
        "mode": "ON_DEMAND",
        "selection": {"categories": [str(misc.pk)]},
    }
    response = as_user(api_client, storekeeper).post(f"{URL}preview/", body, format="json")
    assert response.status_code == 200, response.data
    assert response.data["count"] == 3
    assert [row["item_name"] for row in response.data["lines"]] == [
        "Article 0",
        "Article 1",
        "Article 2",
    ]
    assert not StockCount.objects.exists()
    empty = {"warehouse": str(store.pk), "mode": "ON_DEMAND", "selection": {}}
    response = as_user(api_client, storekeeper).post(f"{URL}preview/", empty, format="json")
    assert (response.status_code, response.data["code"]) == (400, "empty_selection")


def test_on_demand_count_through_the_api(api_client, storekeeper, manager, make_item, store):
    chosen = make_item("Choisi", warehouse=store)
    make_item("Autre", warehouse=store)
    body = {
        "warehouse": str(store.pk),
        "mode": "ON_DEMAND",
        "planned_on": "2026-12-01",
        "selection": {"items": [str(chosen.pk)]},
    }
    response = as_user(api_client, storekeeper).post(URL, body, format="json")
    assert response.status_code == 201, response.data
    assert response.data["code"].startswith("INV-")
    assert [line["item_name"] for line in response.data["lines"]] == ["Choisi"]
    assert response.data["planned_on"] == "2026-12-01"
    assert as_user(api_client, manager).post(URL, body, format="json").status_code == 403


def test_other_site_count_is_hidden(api_client, make_member, count):
    from apps.core.tests.factories import SiteFactory

    other = SiteFactory(organisation=count.warehouse.site.organisation, code="SOU")
    outsider = make_member("storekeeper", other)
    client = as_user(api_client, outsider)
    assert client.get(f"{URL}{count.pk}/").status_code == 404
    body = {"warehouse": str(count.warehouse_id), "mode": "ANNUAL"}
    assert client.post(URL, body, format="json").status_code == 400


def test_count_due_summary(api_client, storekeeper, make_item, store):
    due_a = make_item("A dû", warehouse=store)
    ItemClassification.objects.create(
        item=due_a,
        importance="A",
        xyz="X",
        fsn="F",
        segment="A-X-F",
        computed_at="2026-11-01T00:00Z",
    )
    make_item("Non classé", warehouse=store)
    response = as_user(api_client, storekeeper).get("/api/v1/stock/count-due/")
    assert response.status_code == 200, response.data
    [row] = response.data
    assert row["warehouse_code"] == store.code
    assert (row["A"], row["B"], row["C"], row["unclassified"], row["total"]) == (1, 0, 0, 1, 2)


def test_stock_line_shows_last_and_next_count(api_client, storekeeper, make_item, store):
    from datetime import date

    from apps.inventory.models import ItemStock

    item = make_item("Compté", warehouse=store)
    item.count_frequency_days = 90
    item.save(update_fields=["count_frequency_days"])
    ItemStock.objects.filter(item=item).update(last_counted_on=date(2026, 9, 1))
    never = make_item("Jamais", warehouse=store)
    client = as_user(api_client, storekeeper)
    [row] = client.get("/api/v1/stock/", {"item": str(item.pk)}).data["results"]
    assert (row["last_counted_on"], row["next_count_on"]) == ("2026-09-01", "2026-11-30")
    [row] = client.get("/api/v1/stock/", {"item": str(never.pk)}).data["results"]
    assert (row["last_counted_on"], row["next_count_on"]) == (None, None)
