from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class AssetsConfig(AppConfig):
    name = "apps.assets"
    label = "assets"
    verbose_name = _("Machines et composants")

    def ready(self) -> None:
        from apps.assets.models import (
            Asset,
            AssetClass,
            AssetClassAttribute,
            AssetSupplier,
            BomLine,
            CriticalityGrid,
            MachineTemplate,
            TemplateBomLine,
            TemplateNode,
        )
        from apps.assets.services import assets, classes
        from apps.core.services import audit
        from apps.locations import services as locations

        audit.register(AssetClass, organisation="organisation_id")
        audit.register(AssetClassAttribute, organisation="asset_class.organisation_id")
        # L'usage change à chaque relevé de compteur : hors du journal (lot 15).
        audit.register(
            Asset,
            organisation="site.organisation_id",
            exclude=("path", "version", "usage_since_install", "life_alert_sent_at"),
        )
        from apps.assets.importers.meter_readings import MeterReadingsImporter
        from apps.assets.models import Meter
        from apps.core import importers as meter_importers

        meter_importers.register(MeterReadingsImporter())

        audit.register(
            Meter,
            organisation="asset.site.organisation_id",
            exclude=("current_value", "last_reading_at", "avg_daily_usage"),
        )
        audit.register(CriticalityGrid, organisation="organisation_id")
        audit.register(AssetSupplier, organisation="asset.site.organisation_id")
        audit.register(MachineTemplate, organisation="organisation_id")
        audit.register(TemplateNode, organisation="template.organisation_id")
        audit.register(BomLine, organisation="asset.site.organisation_id")
        audit.register(TemplateBomLine, organisation="template.organisation_id")

        # Un emplacement qui accueille des machines, une famille utilisée : pas de suppression.
        locations.register_usage_check(assets.machines_on_location)
        classes.register_usage_check(assets.assets_of_class)
        classes.register_usage_check(assets.templates_of_class)
        # Un article d'une nomenclature (ou pièce de remplacement) ne se supprime pas.
        from apps.assets.services import bom
        from apps.inventory.services import items as item_services

        item_services.register_usage_check(bom.item_usage)

        from apps.assets.api.assets import register_search
        from apps.assets.services.suppliers import company_machines
        from apps.core import targets
        from apps.core.api.companies import register_company_machines

        register_search()
        register_company_machines(company_machines)
        # Documents (notice, schémas, certificat CE…) et commentaires sur une machine.
        targets.register(
            Asset,
            view_perm="assets.view_asset",
            change_perm="assets.change_asset",
            site="site_id",
            organisation="site.organisation_id",
        )

        # Jeu de démonstration (commande seed_demo).
        from apps.assets.seed import seed_assets, seed_bom, seed_templates
        from apps.core.seed import register_seeder

        register_seeder(seed_assets)
        register_seeder(seed_templates)
        register_seeder(seed_bom)

        # Imports Excel/CSV (Administration › Imports).
        from apps.assets.importers.assets import AssetsImporter
        from apps.assets.importers.components import ComponentsImporter
        from apps.assets.importers.locations import LocationsImporter
        from apps.core import importers

        importers.register(LocationsImporter())
        importers.register(AssetsImporter())
        importers.register(ComponentsImporter())

        from apps.assets.importers.bom import BomImporter

        importers.register(BomImporter())
