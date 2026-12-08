from django.apps import AppConfig
from django.db.models.signals import post_migrate
from django.utils.translation import gettext_lazy as _


class CoreConfig(AppConfig):
    name = "apps.core"
    label = "core"
    verbose_name = _("Socle")

    def ready(self) -> None:
        from django.db.models.signals import post_save

        from apps.core import targets
        from apps.core.models import (
            Company,
            CompanyContact,
            CostCenter,
            Document,
            LookupValue,
            NumberingSequence,
            Organisation,
            Role,
            Site,
            SiteMembership,
            UnitOfMeasure,
            User,
        )
        from apps.core.rbac import sync_system_roles_handler
        from apps.core.services import audit, reference_data

        audit.register(Organisation, organisation="pk")
        audit.register(Site, organisation="organisation_id")
        audit.register(
            User, organisation="organisation_id", exclude=("password", "last_login", "date_joined")
        )
        audit.register(Role, organisation="organisation_id")
        audit.register(SiteMembership, organisation="user.organisation_id")
        audit.register(LookupValue, organisation="organisation_id")
        audit.register(UnitOfMeasure, organisation="organisation_id")
        audit.register(CostCenter, organisation="site.organisation_id")
        audit.register(
            NumberingSequence, organisation="organisation_id", exclude=("current_period",)
        )

        audit.register(Company, organisation="organisation_id", exclude=("total_lead_time_days",))
        audit.register(CompanyContact, organisation="company.organisation_id")
        audit.register(Document, organisation="organisation_id")

        from apps.core.api.search import register_core_providers

        register_core_providers()

        from apps.core import importers
        from apps.core.importers.suppliers import SuppliersImporter

        importers.register(SuppliersImporter())

        # Objets qui acceptent documents et commentaires (lot 2.2).
        targets.register(
            Site,
            view_perm="core.view_site",
            change_perm="core.change_site",
            site="pk",
            organisation="organisation_id",
        )
        targets.register(
            Company,
            view_perm="core.view_company",
            change_perm="core.change_company",
            site=None,
            organisation="organisation_id",
        )

        post_save.connect(
            reference_data.ensure_reference_data_on_create,
            sender=Organisation,
            dispatch_uid="core.ensure_reference_data",
        )

        # Sans `sender` : le dernier appel voit les permissions de toutes les apps.
        post_migrate.connect(sync_system_roles_handler, dispatch_uid="core.sync_system_roles")
        post_migrate.connect(
            reference_data.ensure_all_organisations, dispatch_uid="core.ensure_reference_data_all"
        )
