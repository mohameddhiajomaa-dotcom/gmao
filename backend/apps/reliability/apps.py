from django.apps import AppConfig


class ReliabilityConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.reliability"
    label = "reliability"
    verbose_name = "Fiabilité"

    def ready(self):
        from apps.core import targets
        from apps.core.services import audit
        from apps.reliability.models import Fmea, FmeaGrid
        from apps.reliability.services.fmeas import can_access

        audit.register(Fmea, organisation="organisation_id")
        audit.register(FmeaGrid, organisation="organisation_id")
        # Pièces jointes et commentaires : une AMDEC générique n'a pas de site.
        targets.register(
            Fmea,
            view_perm="reliability.view_fmea",
            change_perm="reliability.change_fmea",
            site="site_id",
            organisation="organisation_id",
            access=can_access,
        )
        # Jeu de démonstration (lot 22.1) : après les demandes de prix (app enregistrée après
        # les achats dans INSTALLED_APPS).
        from apps.core.seed import register_seeder
        from apps.reliability.seed import seed_reliability

        register_seeder(seed_reliability)
        # Lot 22.2 : composant défaillant des pannes de l'historique (MTBF par type).
        from apps.reliability.seed_failed_components import seed_failed_components

        register_seeder(seed_failed_components)
        # Lot 29.2 : analyses de Weibull, une fois les pannes de l'historique en place.
        from apps.reliability.seed_weibull import seed_weibull

        register_seeder(seed_weibull)
