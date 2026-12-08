from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AnalyticsConfig(AppConfig):
    name = "apps.analytics"
    label = "analytics"
    verbose_name = _("Pilotage")

    def ready(self) -> None:
        # Vues de démonstration de l'accueil (E43), après les machines et les OT.
        from apps.analytics.seed import seed_dashboard_views
        from apps.core.seed import register_seeder

        register_seeder(seed_dashboard_views)
