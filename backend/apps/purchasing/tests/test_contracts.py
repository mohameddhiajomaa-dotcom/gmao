from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.core.models import Notification
from apps.purchasing.models import Contract
from apps.purchasing.services import contracts

pytestmark = pytest.mark.django_db


@pytest.fixture
def machine(site):
    from apps.assets.services import assets, classes

    family = classes.create_class(
        organisation=site.organisation, kind="MACHINE_FAMILY", code="PRS", name="Presse"
    )
    return assets.create_asset(
        site=site, node_type="MACHINE", asset_class=family, code="PR-400", name="Presse 400 t"
    )


def contract(site, company, ends_in, *, code="CT-1", assets=None, **fields):
    today = timezone.localdate()
    return contracts.save_contract(
        Contract(
            site=site,
            company=company,
            code=code,
            contract_type=fields.pop("contract_type", "MAINTENANCE"),
            title="Maintenance presses",
            starts_on=today - timedelta(days=300),
            ends_on=today + timedelta(days=ends_in),
            **fields,
        ),
        user=None,
        assets=assets,
    )


def test_end_before_start_refused(site, local):
    with pytest.raises(ValidationError) as error:
        contract(site, local, -400)
    assert "ends_on" in error.value.message_dict


def test_a_machine_of_another_site_refused(site, other_site, local):
    from apps.assets.services import assets, classes

    family = classes.create_class(
        organisation=site.organisation, kind="MACHINE_FAMILY", code="CMP", name="Compresseur"
    )
    elsewhere = assets.create_asset(
        site=other_site, node_type="MACHINE", asset_class=family, code="CP-9", name="Compresseur"
    )
    with pytest.raises(ValidationError) as error:
        contract(site, local, 100, assets=[elsewhere])
    assert "assets" in error.value.message_dict


def test_expiring_contracts(org, site, local):
    soon = contract(site, local, 20, code="CT-SOON")
    contract(site, local, 90, code="CT-LATER")
    assert list(contracts.expiring(org, 30)) == [soon]


def test_the_alert_goes_once_to_buyers_and_managers(
    org, site, local, buyer, make_member, storekeeper
):
    manager = make_member("maintenance_manager", site)
    technician = make_member("technician", site)
    contract(site, local, 20, code="CT-SOON", notice_days=30)
    contract(site, local, 60, code="CT-LATER", notice_days=30)
    assert contracts.alert_expiring() == 1
    recipients = set(
        Notification.objects.filter(event_type="CONTRACT_EXPIRING").values_list(
            "recipient", flat=True
        )
    )
    assert {buyer.pk, manager.pk} <= recipients
    assert technician.pk not in recipients
    assert contracts.alert_expiring() == 0


def test_contracts_api_filters(api_client, buyer, site, local, machine):
    covered = contract(site, local, 20, code="CT-PR400", assets=[machine])
    contract(site, local, 200, code="CT-OTHER")
    api_client.force_authenticate(buyer)
    rows = api_client.get("/api/v1/contracts/", {"asset": str(machine.pk)}).json()["results"]
    assert [row["code"] for row in rows] == [covered.code]
    rows = api_client.get("/api/v1/contracts/", {"expiring_within": 30}).json()["results"]
    assert [row["code"] for row in rows] == ["CT-PR400"]
    response = api_client.post(
        "/api/v1/contracts/",
        {
            "site": str(site.pk),
            "company": str(local.pk),
            "code": "ct-new",
            "contract_type": "WARRANTY",
            "title": "Garantie",
            "starts_on": "2026-01-01",
            "ends_on": "2027-01-01",
            "assets": [str(machine.pk)],
        },
        format="json",
    )
    assert response.status_code == 201, response.data
    assert response.json()["code"] == "CT-NEW"


def test_documents_attach_to_contracts(site, local, buyer, storekeeper):
    from rest_framework.exceptions import PermissionDenied

    from apps.core import targets

    row = contract(site, local, 90)
    key = f"purchasing.contract:{row.pk}"
    assert targets.resolve(buyer, key, write=True) == row
    assert targets.resolve(storekeeper, key) == row
    with pytest.raises(PermissionDenied):
        targets.resolve(storekeeper, key, write=True)
