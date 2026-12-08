from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class WorkConfig(AppConfig):
    name = "apps.work"
    label = "work"
    verbose_name = _("Interventions")

    def ready(self) -> None:
        from django.db.models.signals import post_migrate, post_save

        from apps.core import targets
        from apps.core.models import Organisation
        from apps.core.services import audit
        from apps.work.models import WorkOrderStatus, WorkOrderTransition, WorkRequest
        from apps.work.selectors import request_attachment_access
        from apps.work.services import workflow

        audit.register(WorkOrderStatus, organisation="organisation_id")
        audit.register(WorkOrderTransition, organisation="organisation_id")
        audit.register(WorkRequest, organisation="organisation_id")

        # Photos d'une DI : droits de la DI (le demandeur et sa demande), pas du site seul.
        targets.register(
            WorkRequest,
            view_perm="work.view_workrequest",
            change_perm="work.change_workrequest",
            site="site_id",
            organisation="organisation_id",
            access=request_attachment_access,
        )

        from apps.work.models import BaseState, WorkOrder
        from apps.work.services import orders

        audit.register(WorkOrder, organisation="organisation_id")
        from apps.work.models import WorkOrderPart, WorkOrderService

        audit.register(WorkOrderPart, organisation="work_order.organisation_id")
        audit.register(WorkOrderService, organisation="work_order.organisation_id")

        # Effets et conditions attachés aux états système (D4, E32).
        workflow.register_hook(BaseState.IN_PROGRESS, orders.on_in_progress)
        workflow.register_hook(BaseState.COMPLETED, orders.on_completed)
        workflow.register_hook(BaseState.WAITING_APPROVAL, orders.on_waiting_approval)
        workflow.register_hook(BaseState.CLOSED, orders.on_closed)
        workflow.register_guard(BaseState.CLOSED, orders.open_children_guard)
        from apps.work.services import labor

        workflow.register_guard(BaseState.COMPLETED, labor.running_timer_guard)
        # Sécurité (lot 6.2) : consignation et permis avant « En cours », déconsignation et
        # permis fermés avant « Terminé » ; une reprise remet la déconsignation à faire.
        from apps.work.services import safety

        workflow.register_guard(BaseState.IN_PROGRESS, safety.missing_for_start)
        workflow.register_guard(BaseState.COMPLETED, safety.missing_for_completion)
        workflow.register_hook(BaseState.IN_PROGRESS, safety.on_resume)
        # Règle 1 : clôture d'un correctif.
        from apps.work.services import closure

        workflow.register_guard(BaseState.CLOSED, closure.rule_01_guard)
        # Règle 2 : la machine repasse « En service » quand plus rien ne la déclare à l'arrêt.
        from apps.work.services import breakdowns

        workflow.register_hook(BaseState.CLOSED, breakdowns.on_work_order_closed)
        workflow.register_hook(BaseState.CANCELLED, breakdowns.on_work_order_cancelled)

        # Lot 8 : réservation des pièces stockées (SPEC 10.3), libérée à la fin de l'OT.
        from apps.work.services import parts_stock

        workflow.register_hook(BaseState.APPROVED, parts_stock.on_approved)
        workflow.register_hook(BaseState.PLANNED, parts_stock.on_approved)
        workflow.register_hook(BaseState.CLOSED, parts_stock.on_finished)
        workflow.register_hook(BaseState.CANCELLED, parts_stock.on_finished)

        # Pièces jointes et commentaires d'un OT : lecture par site, écriture par qui peut le
        # modifier ou l'exécuter.
        from apps.work.selectors import work_order_attachment_access

        targets.register(
            WorkOrder,
            view_perm="work.view_workorder",
            change_perm="work.change_workorder",
            site="site_id",
            organisation="organisation_id",
            access=work_order_attachment_access,
        )

        from apps.work.api.search import register_search

        register_search()

        # Règle 17 : une personne liée à des OT a un historique.
        from apps.people.services.employees import register_history_check
        from apps.work.selectors import employee_history

        register_history_check(employee_history)

        # Workflow par défaut de chaque organisation (D4).
        post_save.connect(
            workflow.ensure_workflow_on_create,
            sender=Organisation,
            dispatch_uid="work.ensure_workflow",
        )
        post_migrate.connect(workflow.ensure_all_workflows, dispatch_uid="work.ensure_workflows")

        # Bibliothèque des codes de défaillance (E33).
        from apps.work.models import FailureCode
        from apps.work.services import failures

        audit.register(FailureCode, organisation="organisation_id")
        post_save.connect(
            failures.ensure_failure_codes_on_create,
            sender=Organisation,
            dispatch_uid="work.ensure_failure_codes",
        )
        post_migrate.connect(
            failures.ensure_all_failure_codes, dispatch_uid="work.ensure_failure_codes_all"
        )

        # Règle 15 (lot 13.1) : une absence signale les affectations d'OT planifiées.
        from apps.people.services.absences import register_absence_listener
        from apps.work.services.reassign import flag_assignments

        register_absence_listener(flag_assignments)

        # Coût réel (E56) : un changement de taux revalorise les pointages de la période.
        from apps.people.services.rates import register_rate_listener

        register_rate_listener(labor.on_rate_change)

        # Jeu de démonstration (après le personnel et les coûts horaires).
        from apps.core.seed import register_seeder
        from apps.work.seed import seed_work, seed_work_history

        register_seeder(seed_work)
        register_seeder(seed_work_history)
        # Lot 18 : paramétrage machine (les relevés hors tolérance notifient les responsables).
        from apps.assets.seed_parameters import seed_parameters

        register_seeder(seed_parameters)
        # Lot 8 : le stock reconstitué a besoin des OT de l'historique (sorties datées).
        from apps.inventory.seed_stock import seed_stock

        register_seeder(seed_stock)
