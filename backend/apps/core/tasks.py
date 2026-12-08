from celery import shared_task


@shared_task(name="core.ping")
def ping() -> str:
    """Tâche de diagnostic : vérifie que le worker répond."""
    return "pong"


@shared_task(name="core.send_password_email")
def send_password_email_task(user_id: str, purpose: str) -> None:
    """Envoie le lien de réinitialisation ou d'invitation (idempotent côté utilisateur :
    un nouveau lien invalide simplement le précédent une fois utilisé)."""
    from apps.core.models import User
    from apps.core.services.passwords import send_password_email

    user = User.objects.filter(pk=user_id, is_active=True).first()
    if user is not None:
        send_password_email(user, purpose)


@shared_task(name="core.send_notification_email")
def send_notification_email(notification_id: str) -> bool:
    """Envoie l'e-mail d'une notification ; sans effet si déjà envoyé (idempotente)."""
    from apps.core.services.notifications import send_email

    return send_email(notification_id)


@shared_task(name="core.run_import_job")
def run_import_job(job_id: str) -> bool:
    """Traite un import en attente ; sans effet s'il est déjà lancé ou terminé (idempotente)."""
    from apps.core.services.imports import run_pending

    return run_pending(job_id)
