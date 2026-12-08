from django.apps import AppConfig


class PreventiveConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.preventive"
    label = "preventive"
    verbose_name = "Maintenance préventive"

    def ready(self):
        from apps.core.services import audit
        from apps.preventive.models import InspectionRoute, JobPlan, PMPlan

        audit.register(JobPlan, organisation="organisation_id")
        audit.register(PMPlan, organisation="site.organisation_id", exclude=("next_due_date",))
        audit.register(InspectionRoute, organisation="site.organisation_id")

        # Réarmement à la clôture et génération sur relevé de compteur (lot 16.1).
        from apps.assets.services.meters import register_reading_listener
        from apps.preventive.services import generation
        from apps.work.models import BaseState
        from apps.work.services import workflow

        workflow.register_hook(BaseState.CLOSED, generation.on_closed)
        # Fenêtre d'opportunité (bloc 3.2) : préventives réalisées pendant un correctif.
        from apps.preventive.services import opportunity

        workflow.register_hook(BaseState.CLOSED, opportunity.on_closed)
        workflow.register_hook(BaseState.CANCELLED, opportunity.on_cancelled)
        register_reading_listener(generation.on_reading)

        # Plans préventifs des modèles de machine (lot 16.2).
        from apps.assets.services import templates as template_services
        from apps.preventive.services import templates as pm_templates

        template_services.register_instantiation_extension(pm_templates.instantiate_plans)
        template_services.register_version_extension(pm_templates.copy_template_plans)
        # Préventif conditionnel (lot 27.2) : une alerte de mesure peut générer un OT.
        from apps.monitoring.services import alerts as monitoring_alerts
        from apps.preventive.services.generation import on_alert

        monitoring_alerts.register_hook(on_alert)
