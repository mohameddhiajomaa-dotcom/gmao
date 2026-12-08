"""Jeu de démonstration du lot 21.1 : quatre demandes de prix (brouillon, en retard de réponse,
trois offres à comparer, close avec un BC brouillon)."""

import pytest
from django.utils import timezone

from apps.assets.seed import seed_assets, seed_bom
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.inventory.seed_stock import seed_stock
from apps.locations.seed import seed_locations
from apps.people.seed import seed_people, seed_rates
from apps.purchasing.models import PurchaseOrder, Rfq
from apps.purchasing.seed import seed_purchasing
from apps.purchasing.seed_rfqs import seed_rfqs
from apps.purchasing.seed_scoring import seed_scoring
from apps.purchasing.seed_tracking import seed_tracking
from apps.purchasing.services import rfq_comparison
from apps.work.seed import seed_work, seed_work_history

pytestmark = pytest.mark.django_db


def test_seed_rfqs_twice(django_capture_on_commit_callbacks):
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets, seed_bom, seed_people, seed_rates):
        seeder(org)
    seed_work(org)
    seed_work_history(org)
    seed_stock(org)
    with django_capture_on_commit_callbacks(execute=True):
        seed_purchasing(org)
        seed_tracking(org)
        seed_scoring(org)
        summary = seed_rfqs(org)
        assert seed_rfqs(org) == "demandes de prix : déjà présentes"
    assert summary.startswith("demandes de prix : 4")
    rfqs = list(Rfq.objects.filter(organisation=org).order_by("code"))
    assert sorted(rfq.status for rfq in rfqs) == ["CLOSED", "DRAFT", "SENT", "SENT"]
    closed = next(rfq for rfq in rfqs if rfq.status == "CLOSED")
    assert PurchaseOrder.objects.filter(quote__rfq=closed, status="DRAFT").count() == 1
    compared = max(rfqs, key=lambda rfq: rfq.quotes.count())
    assert compared.status == "SENT" and compared.quotes.count() == 3
    columns = rfq_comparison.compare(compared)["suppliers"]
    assert {column["quote"]["currency"] for column in columns} == {"TND", "EUR"}
    assert any(not column["complete"] for column in columns)
    assert all(column["total_tnd"] is not None for column in columns)
    assert any(column["supplier_status"] == "UNDER_EVALUATION" for column in columns)
    late = [rfq for rfq in rfqs if rfq.status == "SENT" and not rfq.quotes.exists()]
    assert len(late) == 1 and late[0].response_due_on < timezone.localdate()
