"""Vues de démonstration de l'accueil (E43).

Le responsable maintenance a deux vues (les presses de Sfax sur 3 mois, Sousse sur 12 mois), la
direction une (l'année en cours). Personne n'a de vue active : chacun arrive sur sa « Vue par
défaut » et choisit une vue dans la liste « Vue : … »."""

from django.db import transaction

from apps.analytics.models import DashboardLayout, DashboardView
from apps.analytics.services import dashboard
from apps.assets.models import Asset, AssetClass, NodeType
from apps.assets.models.classes import AssetClassKind
from apps.core.models import Organisation, Site, User

PLAN = {
    "responsable@demo.gmao": [
        (
            "Presses Sfax — 3 mois",
            [
                ("site_kpis", {"sites": ["SFX"], "families": "presses", "period": "last_3_months"}),
                (
                    "month_costs",
                    {"sites": ["SFX"], "families": "presses", "period": "last_3_months"},
                ),
                ("overdue_work_orders", {"sites": ["SFX"], "families": "presses"}),
                ("stopped_machines", {"sites": ["SFX"]}),
                ("requests_to_triage", {"sites": ["SFX"]}),
            ],
        ),
        (
            "Sousse — 12 mois",
            [
                ("site_kpis", {"sites": ["SOU"], "period": "last_12_months"}),
                ("month_costs", {"sites": ["SOU"], "period": "last_12_months"}),
                ("top_machines", {"sites": ["SOU"], "period": "last_12_months"}),
                ("overdue_work_orders", {"sites": ["SOU"]}),
            ],
        ),
    ],
    "direction@demo.gmao": [
        (
            "Direction — année en cours",
            [
                ("site_kpis", {"period": "this_year"}),
                ("month_costs", {"period": "this_year"}),
                ("top_machines", {"period": "this_year"}),
                ("stopped_machines", {}),
            ],
        ),
    ],
}


def _summary(org) -> str:
    rows = DashboardView.objects.filter(user__organisation=org)
    return f"vues de l'accueil : {rows.count()}"


def _presses(org, site_codes: list[str]) -> list[str]:
    """Familles de presses qui ont au moins une machine sur les sites donnés."""
    families = AssetClass.objects.filter(
        organisation=org, kind=AssetClassKind.MACHINE_FAMILY, code__startswith="PRS"
    )
    used = Asset.objects.filter(
        node_type=NodeType.MACHINE,
        site__organisation=org,
        site__code__in=site_codes,
        asset_class__in=families,
    ).values_list("asset_class_id", flat=True)
    return [
        str(pk) for pk in families.filter(pk__in=used).order_by("code").values_list("pk", flat=True)
    ]


def _filters(org, wanted: dict) -> dict:
    sites = {site.code: str(site.pk) for site in Site.objects.filter(organisation=org)}
    codes = wanted.get("sites", [])
    result = {"sites": [sites[code] for code in codes if code in sites]}
    if wanted.get("families") == "presses":
        result["families"] = _presses(org, codes)
    if wanted.get("period"):
        result["period"] = wanted["period"]
    return result


@transaction.atomic
def seed_dashboard_views(org: Organisation) -> str:
    """Idempotent : un utilisateur qui a déjà une vue n'en reçoit pas d'autre."""
    for email, views in PLAN.items():
        user = User.objects.filter(organisation=org, email=email).first()
        if user is None or DashboardView.objects.filter(user=user).exists():
            continue
        available = set(dashboard.available_codes(user))
        for name, cards in views:
            widgets = [
                {"code": code, "visible": True, "filters": _filters(org, wanted)}
                for code, wanted in cards
                if code in available
            ]
            dashboard.create_view(user, name, widgets)
        DashboardLayout.objects.filter(user=user).update(active_view=None)
    return _summary(org)
