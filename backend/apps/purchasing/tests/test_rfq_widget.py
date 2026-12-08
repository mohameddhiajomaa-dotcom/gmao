"""Lot 21.1 (E76) : widget d'accueil « Demandes de prix en cours » de l'acheteur."""

from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.analytics.widgets import ROLE_DEFAULTS
from apps.purchasing.services import rfqs

pytestmark = pytest.mark.django_db
URL = "/api/v1/dashboard/widgets/"
D = Decimal


def widget(api_client, user, code):
    api_client.force_authenticate(user)
    response = api_client.get(f"{URL}{code}/")
    assert response.status_code == 200, response.data
    return response.json()


def test_rfq_widget_lists_overdue_first(api_client, buyer, site, other_site, bearing, local):
    def make(target_site, *, send=False, due=None):
        rfq = rfqs.create(
            site=target_site,
            user=buyer,
            items=[{"item": bearing, "quantity": D(3)}],
            suppliers=[local],
        )
        if send:
            rfqs.send(rfq, user=buyer, notify=False)
        if due is not None:
            rfqs.update(rfq, user=buyer, response_due_on=due)
        return rfq

    today = timezone.localdate()
    draft = make(site)
    waiting = make(site, send=True, due=today + timedelta(days=5))
    late = make(site, send=True, due=today - timedelta(days=1))
    closed = make(site, send=True)
    rfqs.cancel(closed, user=buyer, reason="Doublon")
    body = widget(api_client, buyer, "rfqs_in_progress")
    assert [item["code"] for item in body["items"]] == [late.code, waiting.code, draft.code]
    assert body["items"][0]["kind"] == "rfq" and body["items"][0]["overdue"] is True
    assert "0 / 1" in body["items"][0]["detail"]
    values = {row["key"]: row["value"] for row in body["values"]}
    assert values == {"late": 1, "sent": 2, "draft": 1}
    assert body["total"] == 3


def test_rfq_widget_respects_sites(api_client, make_member, site, other_site, buyer, bearing):
    rfqs.create(site=other_site, user=buyer, items=[{"item": bearing, "quantity": D(1)}])
    assert widget(api_client, make_member("buyer", site), "rfqs_in_progress")["total"] == 0


def test_buyer_default_layout():
    assert ROLE_DEFAULTS["buyer"] == [
        "purchase_requests_to_process",
        "rfqs_in_progress",  # lot 21.1
        "late_orders",
        "supply_risks",
    ]
