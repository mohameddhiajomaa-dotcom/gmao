"""Tâches de la surveillance : instantané quotidien de la santé des machines (lot 28, E83) ;
prédictions de la nuit (lot 29.1, E85)."""

from celery import shared_task


@shared_task(name="monitoring.snapshot_health")
def snapshot_health() -> int:
    """Instantané du jour (fuseau de chaque organisation) de toutes les machines en service."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from apps.assets.models import Asset, NodeType
    from apps.core.models import Organisation
    from apps.monitoring.services import health

    total = 0
    for organisation in Organisation.objects.all():
        machines = Asset.objects.filter(
            site__organisation=organisation, node_type=NodeType.MACHINE
        ).exclude(status="DECOMMISSIONED")
        day = datetime.now(ZoneInfo(organisation.timezone or "Africa/Tunis")).date()
        total += health.snapshot(machines, day=day)
    return total


@shared_task(name="monitoring.run_predictions")
def run_predictions() -> int:
    """Ré-entraîne et note tous les points actifs des machines en service (anomalies, durée de
    vie résiduelle) ; renvoie le nombre de points calculés."""
    from apps.monitoring.models import MeasurementPoint
    from apps.monitoring.services import predictive

    points = (
        MeasurementPoint.objects.filter(is_active=True)
        .exclude(asset__status="DECOMMISSIONED")
        .select_related("organisation")
        .order_by("organisation_id", "code")
    )
    return predictive.run_points(points)
