"""Le jeu de démonstration remplit les widgets du stock et des achats (lot 12.2, livraison 2A)."""

import pytest

from apps.analytics.widgets import REGISTRY
from apps.core.models import User
from apps.core.seed import run_seeders, seed_core

pytestmark = pytest.mark.django_db

EXPECTED = {
    "magasinier@demo.gmao": (
        "stock_alerts",
        "expected_receipts",
        "counts_to_do",
        "rotable_repairs",
    ),
    "acheteur@demo.gmao": ("purchase_requests_to_process", "late_orders", "supply_risks"),
    "responsable@demo.gmao": ("purchase_request_approvals",),
    "direction@demo.gmao": ("supplier_on_time",),
}


def test_demo_fills_the_supply_widgets(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        org = seed_core("Demo-2026!")
        run_seeders(org)
    empty = []
    for email, codes in EXPECTED.items():
        user = User.objects.get(organisation=org, email=email)
        for code in codes:
            widget = REGISTRY[code]
            assert widget.available(user), (email, code)
            if widget.render(user)["total"] == 0:
                empty.append((email, code))
    assert empty == []
