"""Notifications in-app et par e-mail, selon les préférences de chaque destinataire."""

from collections.abc import Iterable
from contextlib import contextmanager
from contextvars import ContextVar

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone, translation
from django.utils.translation import gettext as _

from apps.core.models import EventType, Notification, NotificationPreference, User

DEFAULT_CHANNELS = {"in_app": True, "email": True}


def channels_for(user: User) -> dict[str, dict[str, bool]]:
    """Canaux voulus par l'utilisateur pour chaque événement (défaut : les deux)."""
    channels = {event: dict(DEFAULT_CHANNELS) for event in EventType.values}
    for pref in NotificationPreference.objects.filter(user=user):
        channels[pref.event_type] = {"in_app": pref.in_app, "email": pref.email}
    return channels


_suppressed: ContextVar[bool] = ContextVar("notifications_suppressed", default=False)


@contextmanager
def suppressed():
    """Aucune notification créée ni envoyée à l'intérieur (ex. jeu de démonstration historique)."""
    token = _suppressed.set(True)
    try:
        yield
    finally:
        _suppressed.reset(token)


@transaction.atomic
def notify(
    recipients: Iterable[User], event_type: str, *, title: str, body: str = "", link: str = ""
) -> list[Notification]:
    if _suppressed.get():
        return []
    created = []
    for user in recipients:
        if not user.is_active:
            continue
        wanted = channels_for(user)[event_type]
        if not (wanted["in_app"] or wanted["email"]):
            continue
        notification = Notification.objects.create(
            recipient=user,
            event_type=event_type,
            title=title[:200],
            body=body,
            link=link,
            in_app=wanted["in_app"],
            email=wanted["email"],
        )
        created.append(notification)
        if wanted["email"]:
            schedule_email(notification)
    return created


def schedule_email(notification: Notification) -> None:
    from apps.core.tasks import send_notification_email

    notification_id = str(notification.pk)
    transaction.on_commit(lambda: send_notification_email.delay(notification_id))


@transaction.atomic
def send_email(notification_id) -> bool:
    """Envoie l'e-mail une seule fois (relancer la tâche ne renvoie rien)."""
    notification = (
        Notification.objects.select_for_update()
        .select_related("recipient")
        .filter(pk=notification_id)
        .first()
    )
    if notification is None or notification.emailed_at or not notification.email:
        return False
    user = notification.recipient
    with translation.override(user.language or settings.LANGUAGE_CODE):
        parts = [notification.title]
        if notification.body:
            parts.append(notification.body)
        if notification.link:
            parts.append(f"{settings.FRONTEND_URL}{notification.link}")
        parts.append(_("Vous pouvez régler vos notifications depuis votre menu utilisateur."))
    send_mail(notification.title, "\n\n".join(parts), settings.DEFAULT_FROM_EMAIL, [user.email])
    notification.emailed_at = timezone.now()
    notification.save(update_fields=["emailed_at"])
    return True


def set_preferences(user: User, rows: Iterable[dict]) -> None:
    for row in rows:
        NotificationPreference.objects.update_or_create(
            user=user,
            event_type=row["event_type"],
            defaults={"in_app": row["in_app"], "email": row["email"]},
        )
