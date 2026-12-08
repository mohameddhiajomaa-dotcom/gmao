"""Tâches du stock (lot 11.1)."""

from celery import shared_task


@shared_task(name="inventory.classify_items")
def classify_items() -> int:
    """Classification multicritère des articles, le 1er du mois à 04:30."""
    from apps.inventory.services.classification import classify_all

    return classify_all()


@shared_task(name="inventory.recompute_replenishment")
def recompute_replenishment() -> int:
    """Propositions de seuils de réapprovisionnement (lot 11.3), le 1er du mois à 05:00."""
    from apps.inventory.services.replenishment import recompute_all

    return recompute_all()
