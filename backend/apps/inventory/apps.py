from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class InventoryConfig(AppConfig):
    name = "apps.inventory"
    label = "inventory"
    verbose_name = _("Pièces de rechange")

    def ready(self) -> None:
        from apps.core import targets
        from apps.core.services import audit
        from apps.inventory.api.items import register_search
        from apps.inventory.models import (
            Bin,
            Item,
            ItemCategory,
            ItemCategoryAttribute,
            ItemEquivalence,
            ItemReference,
            ItemScoring,
            ReplenishmentPolicy,
            StockCount,
            Warehouse,
        )

        audit.register(ItemCategory, organisation="organisation_id")
        audit.register(ItemCategoryAttribute, organisation="category.organisation_id")
        audit.register(Item, organisation="organisation_id")
        audit.register(ItemReference, organisation="item.organisation_id", exclude=("normalized",))
        audit.register(ItemEquivalence, organisation="item.organisation_id")
        audit.register(ItemScoring, organisation="organisation_id")
        audit.register(Warehouse, organisation="site.organisation_id")
        audit.register(Bin, organisation="warehouse.site.organisation_id")
        audit.register(StockCount, organisation="warehouse.site.organisation_id")
        audit.register(
            ReplenishmentPolicy,
            organisation="item_stock.warehouse.site.organisation_id",
            exclude=("computed", "computed_at", "last_reviewed_on", "safety_alert_at"),
        )
        register_search()
        # Photo, plan, fiche technique et commentaires sur un article (référentiel commun).
        targets.register(
            Item,
            view_perm="inventory.view_item",
            change_perm="inventory.change_item",
            site=None,
            organisation="organisation_id",
        )

        # Jeu de démonstration (commande seed_demo), avant celui des machines.
        from apps.core.seed import register_seeder
        from apps.inventory.seed import seed_items

        register_seeder(seed_items)

        # Imports Excel/CSV (Administration › Imports).
        from apps.core import importers
        from apps.inventory.importers.items import ItemsImporter

        importers.register(ItemsImporter())
