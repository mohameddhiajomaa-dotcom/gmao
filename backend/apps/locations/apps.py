from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class LocationsConfig(AppConfig):
    name = "apps.locations"
    label = "locations"
    verbose_name = _("Emplacements")

    def ready(self) -> None:
        from apps.core import targets
        from apps.core.services import audit
        from apps.locations.api.views import register_search
        from apps.locations.models import FloorPlan, Location

        audit.register(Location, organisation="site.organisation_id", exclude=("path",))
        register_search()
        # Documents (plans, photos) et commentaires sur un emplacement.
        targets.register(
            Location,
            view_perm="locations.view_location",
            change_perm="locations.change_location",
            site="site_id",
            organisation="site.organisation_id",
        )
        # Lot 19.1 : images et fichiers d'origine des plans d'usine.
        targets.register(
            FloorPlan,
            view_perm="locations.view_floorplan",
            change_perm="locations.change_floorplan",
            site="site_id",
            organisation="site.organisation_id",
        )
        audit.register(FloorPlan, organisation="site.organisation_id")

        # Jeu de démonstration (commande seed_demo).
        from apps.core.seed import register_seeder
        from apps.locations.seed import seed_locations

        register_seeder(seed_locations)
