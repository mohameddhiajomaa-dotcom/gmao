"""Clés d'API (lot 24.3, E79).

Une clé `gmao_<préfixe>_<secret>` (32 octets d'aléa) est créée par un administrateur de toute
l'organisation et n'est montrée qu'une fois ; on ne garde que son empreinte SHA-256. À l'usage :
recherche par préfixe, comparaison en temps constant, dernière utilisation notée (au plus une
fois par minute)."""

import hashlib
import hmac
import secrets
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.models import IntegrationClient, IntegrationScope

PREFIX = "gmao_"


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


@transaction.atomic
def create_client(organisation, *, name: str, scopes, actor=None) -> tuple[IntegrationClient, str]:
    name = (name or "").strip()
    scopes = sorted(set(scopes or []))
    errors: dict[str, list[str]] = {}
    if not name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    unknown = [scope for scope in scopes if scope not in IntegrationScope.values]
    if unknown:
        errors["scopes"] = [_("Portée inconnue : %s.") % ", ".join(unknown)]
    if errors:
        raise ValidationError(errors)
    prefix = secrets.token_hex(4)
    while IntegrationClient.objects.filter(key_prefix=prefix).exists():
        prefix = secrets.token_hex(4)
    raw = f"{PREFIX}{prefix}_{secrets.token_urlsafe(32)}"
    client = IntegrationClient.objects.create(
        organisation=organisation,
        name=name,
        key_prefix=prefix,
        key_hash=_hash(raw),
        scopes=scopes,
        created_by=actor,
        updated_by=actor,
    )
    return client, raw


@transaction.atomic
def revoke(client: IntegrationClient, *, actor=None) -> IntegrationClient:
    if client.is_active:
        client.is_active = False
        client.revoked_at = timezone.now()
        client.updated_by = actor
        client.save()
    return client


def authenticate(raw: str) -> IntegrationClient | None:
    """Client actif dont la clé correspond, sinon None."""
    raw = (raw or "").strip()
    if not raw.startswith(PREFIX):
        return None
    prefix = raw[len(PREFIX) :].split("_", 1)[0]
    client = (
        IntegrationClient.objects.filter(key_prefix=prefix, is_active=True)
        .select_related("organisation")
        .first()
    )
    if client is None or not hmac.compare_digest(client.key_hash, _hash(raw)):
        return None
    now = timezone.now()
    if client.last_used_at is None or now - client.last_used_at > timedelta(minutes=1):
        IntegrationClient.objects.filter(pk=client.pk).update(last_used_at=now)
        client.last_used_at = now
    return client
