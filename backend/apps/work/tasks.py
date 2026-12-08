"""Tâches de l'app `work` (lot 26.1, E81) : purge des saisies synchronisées gardées."""

from celery import shared_task


@shared_task(name="work.purge_sync_operations")
def purge_sync_operations() -> int:
    from apps.work.services import mobile_sync

    return mobile_sync.purge()
