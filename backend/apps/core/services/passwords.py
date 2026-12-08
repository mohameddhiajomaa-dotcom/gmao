"""Mot de passe : lien de réinitialisation à usage unique (1 h), invitation, changement."""

from typing import Literal

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import translation
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from django.utils.translation import gettext as _
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.common.exceptions import BusinessRuleError
from apps.core.models import User

Purpose = Literal["reset", "invite"]


def reset_link(user: User) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return f"{settings.FRONTEND_URL}/password-reset/confirm?uid={uid}&token={token}"


def send_password_email(user: User, purpose: Purpose) -> None:
    """Envoie le lien, dans la langue de l'utilisateur."""
    with translation.override(user.language or settings.LANGUAGE_CODE):
        if purpose == "invite":
            subject = _("Activez votre compte GMAO Project")
            intro = _(
                "Un compte GMAO Project vient d'être créé pour vous. "
                "Choisissez votre mot de passe :"
            )
        else:
            subject = _("Réinitialisation de votre mot de passe")
            intro = _("Vous avez demandé à réinitialiser votre mot de passe GMAO Project :")
        body = "\n\n".join(
            [
                _("Bonjour %(name)s,") % {"name": user.first_name or user.email},
                intro,
                reset_link(user),
                _("Ce lien est valable une heure et ne peut servir qu'une fois."),
                _("Si vous n'êtes pas à l'origine de cette demande, ignorez ce message."),
            ]
        )
    send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email])


def schedule_password_email(user: User, purpose: Purpose) -> None:
    """Envoie l'e-mail par Celery une fois la transaction validée."""
    from apps.core.tasks import send_password_email_task

    user_id = str(user.pk)
    transaction.on_commit(lambda: send_password_email_task.delay(user_id, purpose))


def request_reset(email: str) -> None:
    """Toujours silencieux : la réponse ne révèle pas si l'adresse existe."""
    user = User.objects.filter(email__iexact=email.strip(), is_active=True).first()
    if user is not None:
        schedule_password_email(user, "reset")


def revoke_refresh_tokens(user: User) -> int:
    """Met en liste noire tous les refresh encore valides de l'utilisateur."""
    revoked = 0
    for token in OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True):
        BlacklistedToken.objects.get_or_create(token=token)
        revoked += 1
    return revoked


def _password_errors(password: str, user: User, field: str) -> None:
    """Erreurs de champ : `ValidationError` Django, traduite en 400 par la vue."""
    try:
        validate_password(password, user)
    except ValidationError as error:
        raise ValidationError({field: list(error.messages)}) from error


@transaction.atomic
def confirm_reset(uid: str, token: str, new_password: str) -> User:
    invalid = BusinessRuleError(
        _("Ce lien n'est plus valide. Demandez-en un nouveau."), code="invalid_token"
    )
    try:
        user = User.objects.get(pk=force_str(urlsafe_base64_decode(uid)), is_active=True)
    except (User.DoesNotExist, ValueError, TypeError, OverflowError, ValidationError):
        raise invalid from None
    if not default_token_generator.check_token(user, token):
        raise invalid
    _password_errors(new_password, user, "new_password")
    user.set_password(new_password)
    user.save(update_fields=["password"])
    revoke_refresh_tokens(user)
    return user


def change_password(user: User, current_password: str, new_password: str) -> None:
    if not user.check_password(current_password):
        raise ValidationError({"current_password": [_("Mot de passe actuel incorrect.")]})
    _password_errors(new_password, user, "new_password")
    user.set_password(new_password)
    user.save(update_fields=["password"])
