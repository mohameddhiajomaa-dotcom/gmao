"""Non-conformités, réclamations et retours fournisseur (lot 10.1, tâche 5)."""

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Notification
from apps.inventory.models import StockMovement
from apps.inventory.services import stock
from apps.purchasing.models import NonConformity
from apps.purchasing.services import nonconformities, receipts

pytestmark = pytest.mark.django_db
D = Decimal


def receive(order, user, received="10", accepted=None, **extra):
    accepted = received if accepted is None else accepted
    line = order.lines.get()
    receipt = receipts.receive(
        order,
        user=user,
        lines=[
            {
                "line": line,
                "quantity_received": D(received),
                "quantity_accepted": D(accepted),
                **extra,
            }
        ],
    )
    return receipt.lines.get()


@pytest.fixture
def refused(sent_order, storekeeper):
    """10 reçus, 8 acceptés, 2 refusés (qualité)."""
    receive(sent_order, storekeeper, "10", "8", nc_type="QUALITY", nc_description="Cages rouillées")
    return NonConformity.objects.get()


@pytest.fixture
def accepted_line(sent_order, storekeeper):
    return receive(sent_order, storekeeper, "10")


def test_a_refusal_opens_a_nonconformity(refused, buyer, bearing, local):
    assert refused.code.startswith("NC-")
    assert (refused.quantity, refused.status, refused.nc_type, refused.in_stock) == (
        D(2),
        "OPEN",
        "QUALITY",
        False,
    )
    assert (refused.supplier, refused.item, refused.description) == (
        local,
        bearing,
        "Cages rouillées",
    )
    assert list(
        Notification.objects.filter(event_type="NONCONFORMITY").values_list("recipient", flat=True)
    ) == [buyer.pk]


def test_claim_emails_the_supplier_after_commit(
    refused, buyer, mailoutbox, django_capture_on_commit_callbacks
):
    with django_capture_on_commit_callbacks(execute=True):
        nc = nonconformities.claim(refused, user=buyer)
    assert (nc.status, nc.claimed_at is not None) == ("CLAIMED", True)
    [mail] = [mail for mail in mailoutbox if nc.code in mail.subject]
    assert mail.to == ["salma@soturoul.tn"] and mail.cc == [buyer.email]
    assert "Cages rouillées" in mail.body


def test_returning_a_refused_quantity_moves_no_stock(refused, buyer):
    before = StockMovement.objects.count()
    nc = nonconformities.record_return(refused, user=buyer, return_ref="RET-14")
    assert (nc.status, nc.return_ref, nc.return_movement) == ("RETURNED", "RET-14", None)
    assert StockMovement.objects.count() == before


def test_declaring_after_receipt_then_returning_takes_stock_out(
    accepted_line, sent_order, storekeeper, bearing, store
):
    nc = nonconformities.declare(
        accepted_line,
        nc_type="DAMAGED",
        quantity=D(3),
        description="Roulements grippés au montage",
        user=storekeeper,
    )
    assert nc.in_stock
    nc = nonconformities.record_return(nc, user=storekeeper)
    movement = nc.return_movement
    assert (movement.movement_type, movement.quantity, movement.unit_cost) == (
        "RETURN_TO_SUPPLIER",
        D(-3),
        D("18.5000"),
    )
    line = stock.line_for(bearing, store)
    assert (line.qty_on_hand, line.qty_on_order) == (D(7), D(3))
    sent_order.refresh_from_db()
    order_line = sent_order.lines.get()
    assert (sent_order.status, order_line.remaining) == ("PARTIALLY_RECEIVED", D(3))


def test_a_return_without_enough_stock_is_refused(accepted_line, storekeeper, bearing, store):
    nc = nonconformities.declare(
        accepted_line, nc_type="DAMAGED", quantity=D(3), description="Grippés", user=storekeeper
    )
    stock.adjust(bearing, store, D(-9), user=None, comment="Inventaire")
    with pytest.raises(ValidationError):
        nonconformities.record_return(nc, user=storekeeper)
    nc.refresh_from_db()
    assert nc.status == "OPEN"


def test_declaring_more_than_accepted_is_refused(accepted_line, storekeeper):
    with pytest.raises(ValidationError):
        nonconformities.declare(
            accepted_line, nc_type="QUALITY", quantity=D(11), description="x", user=storekeeper
        )
    nonconformities.declare(
        accepted_line, nc_type="QUALITY", quantity=D(6), description="x", user=storekeeper
    )
    with pytest.raises(ValidationError):
        nonconformities.declare(
            accepted_line, nc_type="QUALITY", quantity=D(5), description="y", user=storekeeper
        )


def test_closing_needs_a_resolution(refused, buyer):
    with pytest.raises(ValidationError):
        nonconformities.close(refused, user=buyer, resolution="")


def test_closing_with_a_credit_note(refused, buyer):
    nonconformities.claim(refused, user=buyer)
    nc = nonconformities.close(refused, user=buyer, resolution="CREDIT_NOTE", comment="Avoir A-77")
    assert (nc.status, nc.resolution, nc.closed_by) == ("CLOSED", "CREDIT_NOTE", buyer)


def test_derogation_after_a_return_is_refused(refused, buyer):
    nonconformities.record_return(refused, user=buyer)
    with pytest.raises(BusinessRuleError):
        nonconformities.close(refused, user=buyer, resolution="ACCEPTED_WITH_DEROGATION")


def test_derogation_on_a_refused_quantity_enters_stock(refused, buyer, sent_order, bearing, store):
    nonconformities.close(refused, user=buyer, resolution="ACCEPTED_WITH_DEROGATION")
    assert stock.line_for(bearing, store).qty_on_hand == D(10)
    sent_order.refresh_from_db()
    assert (sent_order.status, sent_order.lines.get().quantity_received) == ("RECEIVED", D(10))


def test_storekeeper_declares_and_claims(api_client, storekeeper, accepted_line):
    api_client.force_authenticate(storekeeper)
    response = api_client.post(
        "/api/v1/non-conformities/",
        {
            "receipt_line": str(accepted_line.pk),
            "nc_type": "DAMAGED",
            "quantity": "2",
            "description": "Emballage écrasé",
        },
        format="json",
    )
    assert response.status_code == 201, response.json()
    nc_id = response.json()["id"]
    assert response.json()["in_stock"] is True
    response = api_client.post(f"/api/v1/non-conformities/{nc_id}/claim/")
    assert response.status_code == 200, response.json()
    assert response.json()["status"] == "CLAIMED"
    rows = api_client.get("/api/v1/non-conformities/?status=CLAIMED").json()["results"]
    assert [row["id"] for row in rows] == [nc_id]


def test_maintenance_manager_reads_only(api_client, manager, refused):
    api_client.force_authenticate(manager)
    assert api_client.get("/api/v1/non-conformities/").json()["count"] == 1
    response = api_client.post(f"/api/v1/non-conformities/{refused.pk}/claim/")
    assert response.status_code == 403


def test_photos_attach_to_a_nonconformity(refused, storekeeper, manager):
    from rest_framework.exceptions import PermissionDenied

    from apps.core import targets

    key = f"purchasing.nonconformity:{refused.pk}"
    assert targets.resolve(storekeeper, key, write=True) == refused
    assert targets.resolve(manager, key) == refused
    with pytest.raises(PermissionDenied):
        targets.resolve(manager, key, write=True)


def test_claiming_without_email(refused, buyer, mailoutbox, django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        nc = nonconformities.claim(refused, user=buyer, notify_supplier=False)
    assert nc.status == "CLAIMED"
    assert not [mail for mail in mailoutbox if nc.code in mail.subject]
