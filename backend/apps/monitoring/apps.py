from django.apps import AppConfig


class MonitoringConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.monitoring"
    label = "monitoring"
    verbose_name = "Surveillance"

    def ready(self):
        from apps.core.services import audit
        from apps.monitoring.models import MeasurementAlert, MeasurementPoint

        audit.register(MeasurementPoint, organisation="organisation_id")
        audit.register(MeasurementAlert, organisation="organisation_id")
        # Points de mesure des modèles de machine (lot 27.2, E14) : `assets` ne nous importe pas.
        from apps.assets.services import templates as template_services
        from apps.monitoring.services import templates as point_templates

        template_services.register_instantiation_extension(point_templates.instantiate_points)
        template_services.register_version_extension(point_templates.copy_template_points)
        # Jeu de démonstration (lot 27.2) : en dernier (machines, personnel, gammes en place).
        from apps.core.seed import register_seeder
        from apps.monitoring.seed import seed_monitoring

        register_seeder(seed_monitoring)
        # Lot 28 : historique de la santé des machines, après les relevés.
        from apps.monitoring.seed_health import seed_health

        register_seeder(seed_health)
        # Lot 29.1 : dérive du compresseur CP-01 et prédictions, après la santé.
        from apps.monitoring.seed_predictive import seed_predictive

        register_seeder(seed_predictive)
