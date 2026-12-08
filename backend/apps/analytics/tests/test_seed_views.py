"""Vues de démonstration de l'accueil (E43, tâche 6)."""

import pytest

from apps.analytics.models import DashboardLayout, DashboardView
from apps.analytics.seed import seed_dashboard_views
from apps.analytics.services import filters
from apps.analytics.widgets import REGISTRY
from apps.assets.seed import seed_assets
from apps.core.seed import seed_core
from apps.inventory.seed import seed_items
from apps.locations.seed import seed_locations

pytestmark = pytest.mark.django_db


def test_the_dashboard_views_seed():
    org = seed_core("Demo-2026!")
    for seeder in (seed_locations, seed_items, seed_assets):
        seeder(org)
    summary = seed_dashboard_views(org)
    assert seed_dashboard_views(org) == summary

    names = {
        (view.user.email, view.name)
        for view in DashboardView.objects.filter(user__organisation=org).select_related("user")
    }
    assert names == {
        ("responsable@demo.gmao", "Presses Sfax — 3 mois"),
        ("responsable@demo.gmao", "Sousse — 12 mois"),
        ("direction@demo.gmao", "Direction — année en cours"),
    }
    for view in DashboardView.objects.filter(user__organisation=org).select_related("user"):
        assert view.widgets
        for card in view.widgets:
            fields = REGISTRY[card["code"]].fields
            clean = filters.sanitize(card["filters"], fields=fields, user=view.user).as_dict()
            assert clean == card["filters"], (view.name, card["code"])
    presses = DashboardView.objects.get(name="Presses Sfax — 3 mois")
    assert presses.widgets[0]["filters"]["families"]  # les presses de Sfax
    assert not DashboardLayout.objects.filter(
        user__organisation=org, active_view__isnull=False
    ).exists()
