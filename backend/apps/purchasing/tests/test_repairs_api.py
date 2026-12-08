"""API des réparations de rotables (lot 20.2, E75)."""

from decimal import Decimal

import pytest

from apps.work.models import BaseState, ComponentRepair, WorkOrder

pytestmark = [pytest.mark.django_db, pytest.mark.usefixtures("workshop")]
URL = "/api/v1/component-repairs/"


def call(api_client, user, method, path, body=None):
    api_client.force_authenticate(user)
    return getattr(api_client, method)(path, body, format="json")


def test_send_list_and_return(api_client, storekeeper, removed, store, motor):
    response = call(
        api_client,
        storekeeper,
        "post",
        URL,
        {
            "serial_unit": str(removed.pk),
            "repair_type": "INTERNAL",
            "warehouse": str(store.pk),
            "failure_description": "Bobinage HS",
        },
    )
    assert response.status_code == 201, response.data
    assert (response.data["status"], response.data["serial_number"]) == ("IN_REPAIR", "OLD-1")
    assert response.data["work_order_code"]
    repair_id = response.data["id"]
    listing = call(api_client, storekeeper, "get", URL + "?status=IN_REPAIR")
    assert [row["id"] for row in listing.data["results"]] == [repair_id]
    stock_line = call(api_client, storekeeper, "get", f"/api/v1/stock/?item={motor.pk}")
    assert stock_line.data["results"][0]["qty_in_repair"] == "1.000"
    refused = call(
        api_client, storekeeper, "post", f"{URL}{repair_id}/return/", {"result": "REPAIRED"}
    )
    assert refused.status_code == 400
    WorkOrder.objects.filter(pk=response.data["work_order"]).update(
        base_state=BaseState.COMPLETED, total_cost=Decimal("90")
    )
    done = call(
        api_client,
        storekeeper,
        "post",
        f"{URL}{repair_id}/return/",
        {"result": "REPAIRED", "diagnosis": "Rebobiné"},
    )
    assert done.status_code == 200, done.data
    assert (done.data["status"], done.data["cost"]) == ("CLOSED", "90.000")


def test_overdue_filter_and_cancel(api_client, storekeeper, removed, store, repairer):
    response = call(
        api_client,
        storekeeper,
        "post",
        URL,
        {
            "serial_unit": str(removed.pk),
            "repair_type": "EXTERNAL",
            "repairer": str(repairer.pk),
            "unit_price": "250",
            "expected_return_on": "2020-01-01",
        },
    )
    assert response.status_code == 201, response.data
    assert response.data["is_overdue"] is True
    assert response.data["purchase_order_status"] == "DRAFT"
    late = call(api_client, storekeeper, "get", URL + "?overdue=true")
    assert len(late.data["results"]) == 1
    cancelled = call(api_client, storekeeper, "post", f"{URL}{response.data['id']}/cancel/", {})
    assert cancelled.status_code == 200, cancelled.data
    assert cancelled.data["status"] == "CANCELLED"
    removed.refresh_from_db()
    assert removed.state == "REMOVED"


def test_technician_reads_but_cannot_send(api_client, make_member, site, removed, store):
    technician = make_member("technician", site)
    assert call(api_client, technician, "get", URL).status_code == 200
    response = call(
        api_client,
        technician,
        "post",
        URL,
        {"serial_unit": str(removed.pk), "repair_type": "INTERNAL", "warehouse": str(store.pk)},
    )
    assert response.status_code == 403
    assert not ComponentRepair.objects.exists()
