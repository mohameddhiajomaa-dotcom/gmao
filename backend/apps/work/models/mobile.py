"""Synchronisation de l'application terrain (lot 26.1, E81).

Chaque saisie faite sur le téléphone porte une clé d'idempotence ; son résultat est gardé ici,
une fois pour toutes, par utilisateur et clé : renvoyer la même saisie rend le même résultat sans
la rejouer (conception D10)."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import uuid7


class SyncStatus(models.TextChoices):
    APPLIED = "APPLIED", _("Appliquée")
    CONFLICT = "CONFLICT", _("Conflit")
    REJECTED = "REJECTED", _("Refusée")


class SyncOperation(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="+",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("utilisateur"),
        on_delete=models.CASCADE,
        related_name="+",
    )
    key = models.UUIDField(_("clé d'idempotence"))
    kind = models.CharField(_("type"), max_length=40)
    entity = models.UUIDField(_("objet"), null=True, blank=True)
    status = models.CharField(_("statut"), max_length=10, choices=SyncStatus.choices)
    code = models.CharField(_("code"), max_length=40, blank=True)
    message = models.TextField(_("message"), blank=True)
    errors = models.JSONField(_("erreurs"), default=dict, blank=True)
    detail = models.JSONField(_("détail"), default=dict, blank=True)
    result = models.JSONField(_("résultat"), default=dict, blank=True)
    client_at = models.DateTimeField(_("heure de saisie"), null=True, blank=True)
    created_at = models.DateTimeField(_("reçue le"), auto_now_add=True)

    class Meta:
        verbose_name = _("opération synchronisée")
        verbose_name_plural = _("opérations synchronisées")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["user", "key"], name="work_syncop_user_key_uniq")
        ]
        indexes = [models.Index(fields=["created_at"], name="work_syncop_created_idx")]

    def __str__(self) -> str:
        return f"{self.kind} {self.key} {self.status}"
