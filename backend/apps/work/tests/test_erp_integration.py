"""Lot 24.3 (E79) : clés d'API (portées, révocation) et coûts horaires envoyés par l'ERP."""

from decimal import Decimal

import pytest

from apps.core.models import IntegrationClient
from apps.core.services import integrations
from apps.people.models import EmployeeRate, LaborRate

pytestmark = pytest.mark.django_db
URL = "/api/v1/integrations/erp/labor-rates/"


@pytest.fixture
def key(org, admin):
    _client, raw = integrations.create_client(
        org, name="ERP Sage", scopes=["erp.labor_rates"], actor=admin
    )
    return raw


def put(api_client, raw, body):
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {raw}")
    return api_client.put(URL, body, format="json")


def payload(technician):
    return {
        "labor_rates": [
            {
                "trade": "MEC",
                "category": "TECHNICIAN",
                "hourly_cost": "18.500",
                "valid_from": "2026-01-01",
            },
        ],
        "employee_rates": [
            {
                "employee": technician.employee_number,
                "hourly_cost": "21.000",
                "valid_from": "2026-01-01",
                "external_ref": "PAIE-6",
            },
        ],
    }


def test_key_is_shown_once_and_hashed(api_client, org, admin, make_member):
    api_client.force_authenticate(admin)
    created = api_client.post(
        "/api/v1/integration-clients/",
        {"name": "ERP", "scopes": ["erp.labor_rates"]},
        format="json",
    )
    assert created.status_code == 201, created.data
    raw = created.data["key"]
    assert raw.startswith("gmao_")
    client = IntegrationClient.objects.get(pk=created.data["id"])
    assert raw not in (client.key_hash, client.key_prefix) and len(client.key_hash) == 64
    listed = api_client.get("/api/v1/integration-clients/").data["results"]
    assert "key" not in listed[0] and listed[0]["key_prefix"] == client.key_prefix
    api_client.force_authenticate(make_member("maintenance_manager"))
    assert api_client.get("/api/v1/integration-clients/").status_code == 403


def test_erp_rates_applied_then_replayed(api_client, key, technician, trades):
    first = put(api_client, key, payload(technician))
    assert first.status_code == 200, first.data
    assert first.data == {"created": 2, "updated": 0, "unchanged": 0}
    rate = LaborRate.objects.get(trade=trades["MEC"], category="TECHNICIAN")
    assert (rate.hourly_cost, rate.source) == (Decimal("18.500"), "ERP")
    assert EmployeeRate.objects.get(employee=technician).external_ref == "PAIE-6"
    again = put(api_client, key, payload(technician))
    assert again.data == {"created": 0, "updated": 0, "unchanged": 2}
    changed = payload(technician)
    changed["labor_rates"][0]["hourly_cost"] = "19.000"
    assert put(api_client, key, changed).data == {"created": 0, "updated": 1, "unchanged": 1}
    assert IntegrationClient.objects.get().last_used_at is not None


def test_all_or_nothing(api_client, key, technician):
    body = payload(technician)
    body["employee_rates"].append(
        {"employee": "INCONNU", "hourly_cost": "20", "valid_from": "2026-01-01"}
    )
    response = put(api_client, key, body)
    assert response.status_code == 400
    assert "employee_rates[1]" in response.data["errors"]
    assert not LaborRate.objects.exists() and not EmployeeRate.objects.exists()


def test_refusals(api_client, key, org, admin, technician):
    assert put(api_client, "gmao_deadbeef_faux", payload(technician)).status_code == 401
    other_client, other = integrations.create_client(org, name="Capteurs", scopes=[], actor=admin)
    assert put(api_client, other, payload(technician)).status_code == 403
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {key}")
    assert api_client.get("/api/v1/employees/").status_code == 401
    client = IntegrationClient.objects.get(name="ERP Sage")
    integrations.revoke(client, actor=admin)
    assert put(api_client, key, payload(technician)).status_code == 401


def test_each_key_has_its_own_throttle_identity(org, admin):
    from apps.core.integration_auth import IntegrationPrincipal

    first, _raw = integrations.create_client(org, name="A", scopes=[], actor=admin)
    second, _raw = integrations.create_client(org, name="B", scopes=[], actor=admin)
    assert IntegrationPrincipal(first).pk != IntegrationPrincipal(second).pk
    assert IntegrationPrincipal(first).pk is not None
