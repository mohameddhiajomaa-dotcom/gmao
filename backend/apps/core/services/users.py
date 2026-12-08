"""Comptes utilisateurs : invitation, désactivation, garde « dernier administrateur »."""

from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Organisation, Site, SiteMembership, User
from apps.core.services.passwords import revoke_refresh_tokens, schedule_password_email

ADMIN_ROLE = "admin"


def _org_admin_memberships(organisation_id):
    """Rôles « Administrateur » (système) sur tous les sites, d'utilisateurs actifs."""
    return SiteMembership.objects.filter(
        user__organisation_id=organisation_id,
        user__is_active=True,
        site__isnull=True,
        role__code=ADMIN_ROLE,
        role__is_system=True,
    )


def ensure_not_last_admin(
    organisation_id, *, excluding_user_id=None, excluding_membership_id=None
) -> None:
    remaining = _org_admin_memberships(organisation_id)
    if excluding_user_id is not None:
        remaining = remaining.exclude(user_id=excluding_user_id)
    if excluding_membership_id is not None:
        remaining = remaining.exclude(pk=excluding_membership_id)
    if not remaining.exists():
        raise BusinessRuleError(
            _("L'organisation doit garder au moins un administrateur actif sur tous les sites."),
            code="last_admin",
        )


@transaction.atomic
def create_user(
    *,
    organisation: Organisation,
    email: str,
    first_name: str = "",
    last_name: str = "",
    language: str = "fr",
    default_site: Site | None = None,
) -> User:
    """Crée le compte sans mot de passe : l'utilisateur le choisit depuis l'invitation."""
    user = User.objects.create_user(
        email=email,
        password=None,
        organisation=organisation,
        first_name=first_name,
        last_name=last_name,
        language=language,
        default_site=default_site,
    )
    schedule_password_email(user, "invite")
    return user


@transaction.atomic
def deactivate_user(user: User, *, by: User) -> User:
    if user.pk == by.pk:
        raise BusinessRuleError(
            _("Vous ne pouvez pas désactiver votre propre compte."), code="cannot_deactivate_self"
        )
    if user.organisation_id is not None:
        ensure_not_last_admin(user.organisation_id, excluding_user_id=user.pk)
    user.is_active = False
    user.save(update_fields=["is_active"])
    revoke_refresh_tokens(user)
    return user


def reactivate_user(user: User) -> User:
    user.is_active = True
    user.save(update_fields=["is_active"])
    return user
