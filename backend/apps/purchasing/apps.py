from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class PurchasingConfig(AppConfig):
    name = "apps.purchasing"
    label = "purchasing"
    verbose_name = _("Achats")

    def ready(self) -> None:
        from apps.core.services import audit
        from apps.purchasing.models import (
            Contract,
            NonConformity,
            PurchaseOrder,
            PurchaseRequest,
            Rfq,
            SupplierItem,
            SupplierScoring,
        )

        audit.register(SupplierItem, organisation="item.organisation_id")
        audit.register(Contract, organisation="site.organisation_id")
        audit.register(PurchaseRequest, organisation="organisation_id")
        audit.register(PurchaseOrder, organisation="organisation_id")
        audit.register(NonConformity, organisation="organisation_id")
        audit.register(SupplierScoring, organisation="organisation_id")
        audit.register(Rfq, organisation="organisation_id")

        # Pièces jointes et commentaires (cible commune `app.modèle:uuid`, lot 2.2).
        from apps.core import targets
        from apps.core.rbac import has_site_perm

        targets.register(
            Contract,
            view_perm="purchasing.view_contract",
            change_perm="purchasing.change_contract",
            site="site_id",
            organisation="site.organisation_id",
        )

        def request_access(user, request, write: bool) -> bool:
            if not write:
                return has_site_perm(user, "purchasing.view_purchaserequest", request.site_id)
            return request.requested_by_id == user.pk or has_site_perm(
                user, "purchasing.change_purchaserequest", request.site_id
            )

        targets.register(
            PurchaseRequest,
            view_perm="purchasing.view_purchaserequest",
            change_perm="purchasing.change_purchaserequest",
            site="site_id",
            organisation="organisation_id",
            access=request_access,
        )
        targets.register(
            PurchaseOrder,
            view_perm="purchasing.view_purchaseorder",
            change_perm="purchasing.change_purchaseorder",
            site="site_id",
            organisation="organisation_id",
        )

        targets.register(
            Rfq,
            view_perm="purchasing.view_rfq",
            change_perm="purchasing.change_rfq",
            site="site_id",
            organisation="organisation_id",
        )
        targets.register(
            NonConformity,
            view_perm="purchasing.view_nonconformity",
            change_perm="purchasing.change_nonconformity",
            site="site_id",
            organisation="organisation_id",
        )

        # Jeu de démonstration (commande seed_demo), après le stock (lot 8).
        from apps.core.seed import register_seeder
        from apps.purchasing.seed import seed_purchasing

        register_seeder(seed_purchasing)
        from apps.purchasing.seed_tracking import seed_tracking

        register_seeder(seed_tracking)
        from apps.purchasing.seed_scoring import seed_scoring

        register_seeder(seed_scoring)
        # Classification des articles (lot 11.1) : après l'historique du stock et des achats.
        from apps.inventory.seed_classification import seed_classification

        register_seeder(seed_classification)
        # Inventaires (lot 11.2) : après la classification (fréquences de comptage).
        from apps.inventory.seed_counts import seed_counts

        register_seeder(seed_counts)
        # Réapprovisionnement (lot 11.3) : après les inventaires (seuils sur le stock final).
        from apps.purchasing.seed_replenishment import seed_replenishment

        register_seeder(seed_replenishment)
        # Remplacements de composants (lot 12.1) : après les seuils (sorties sur le stock final).
        from apps.work.seed_components import seed_components

        register_seeder(seed_components)
        # Calendriers, absences et heures sup. (lot 13.1) : après les OT (règle 15 sur un OT
        # planifié).
        from apps.people.seed_calendars import seed_calendars

        register_seeder(seed_calendars)
        # Compétences et formations machine (lot 14.1).
        from apps.people.seed_skills import seed_skills

        register_seeder(seed_skills)
        # Habilitations, aptitudes et exigences d'OT (lot 14.2).
        from apps.people.seed_certifications import seed_certifications

        register_seeder(seed_certifications)
        # Accueils sécurité (lot 23.1) : avant le planning, qui affecte aussi des sous-traitants
        # (règle 14).
        from apps.people.seed_safety import seed_safety, seed_safety_inductions

        register_seeder(seed_safety_inductions)
        # Compteurs et durée de vie des composants (lot 15).
        from apps.assets.seed_meters import seed_meters

        register_seeder(seed_meters)
        # Gammes et plans préventifs (lot 16.1).
        from apps.preventive.seed import seed_preventive

        register_seeder(seed_preventive)
        # Routes, plans des modèles et historique du préventif (lot 16.2).
        from apps.preventive.seed_history import seed_preventive_history

        register_seeder(seed_preventive_history)
        # Planning de démonstration (lot 17.2).
        from apps.work.seed_planning import seed_planning

        register_seeder(seed_planning)
        # Défaillances standardisées (bloc 1).
        from apps.work.seed_failures import seed_failures

        register_seeder(seed_failures)
        # Sécurité des machines (bloc 3.1), après tout l'historique.
        from apps.work.seed_machine_safety import seed_machine_safety

        register_seeder(seed_machine_safety)
        # Gamme de maintenance et fenêtre d'opportunité (bloc 3.2).
        from apps.preventive.seed_opportunity import seed_opportunity

        register_seeder(seed_opportunity)
        # Centre de coût des machines et de leurs OT (bloc 3.3).
        from apps.work.seed_cost_centers import seed_cost_centers

        register_seeder(seed_cost_centers)
        # Plans d'usine (lot 19.1) : après les machines, les magasins et la sécurité des machines.
        from apps.assets.seed_floor_plans import seed_floor_plans

        register_seeder(seed_floor_plans)
        # Compléments des widgets de la phase 2B (lot 19.2).
        from apps.analytics.seed_2b import seed_phase2b

        register_seeder(seed_phase2b)
        # Rotables (lot 20.1) : à la fin, sur le stock et les compteurs reconstitués.
        from apps.inventory.seed_serials import seed_serials

        register_seeder(seed_serials)
        # Réparations de rotables (lot 20.2) : sur les unités du jeu 20.1.
        from apps.work.seed_repairs import seed_repairs

        register_seeder(seed_repairs)
        # Demandes de prix (lot 21.1) : sur les conditions d'achat et le classement 10.2.
        from apps.purchasing.seed_rfqs import seed_rfqs

        register_seeder(seed_rfqs)
        # EPI et profils externes (lot 23.1), à la fin du jeu.
        register_seeder(seed_safety)
        # Incidents et presque-accidents (lot 23.2).
        from apps.work.seed_incidents import seed_incidents

        register_seeder(seed_incidents)
        # Formations (lot 24.1), à la fin : sans effet sur la matrice des compétences.
        from apps.people.seed_trainings import seed_trainings

        register_seeder(seed_trainings)
        # Feuilles de temps (lot 24.2), tout à la fin : leurs semaines sont verrouillées.
        from apps.work.seed_timesheets import seed_timesheets

        register_seeder(seed_timesheets)
        # Application terrain (lot 26.4) : OT du jour et de la semaine du technicien.
        from apps.work.seed_terrain import seed_terrain

        register_seeder(seed_terrain)

        # Règles d'approbation par défaut (Q6) pour chaque organisation.
        from django.db.models.signals import post_migrate, post_save

        from apps.core.models import Organisation
        from apps.purchasing.services import approvals

        post_save.connect(
            approvals.ensure_rules_on_create,
            sender=Organisation,
            dispatch_uid="purchasing_default_approval_rules",
        )
        post_migrate.connect(
            approvals.ensure_all_rules, sender=self, dispatch_uid="purchasing_rules_migrate"
        )
