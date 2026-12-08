"""Tâches planifiées du personnel."""

from celery import shared_task


@shared_task(name="people.certification_alerts")
def certification_alerts() -> int:
    """Alertes 60 et 30 jours avant l'expiration des habilitations et aptitudes (lot 14.2)."""
    from apps.people.services import safety
    from apps.people.services.certifications import send_alerts

    # Lot 23.1 : EPI à renouveler et accueils sécurité qui expirent, même tâche quotidienne.
    return send_alerts() + safety.send_alerts()
