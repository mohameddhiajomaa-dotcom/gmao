"""Tâches planifiées du préventif."""

from celery import shared_task


@shared_task(name="preventive.generate_due")
def generate_due() -> int:
    """Génération quotidienne des OT préventifs échus (lot 16.1), 5 h 30."""
    from apps.preventive.services.generation import generate_due as run

    return len(run())
