from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .organisation import Organisation


class AuditAction(models.TextChoices):
    CREATE = "CREATE", _("Création")
    UPDATE = "UPDATE", _("Modification")
    DELETE = "DELETE", _("Suppression")


class AuditLogEntry(models.Model):
    """Qui a changé quoi, quand, avec l'ancienne et la nouvelle valeur (SPEC § 1)."""

    id = models.BigAutoField(primary_key=True)
    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    content_type = models.ForeignKey(
        "contenttypes.ContentType", verbose_name=_("type d'objet"), on_delete=models.PROTECT
    )
    object_pk = models.CharField(_("identifiant de l'objet"), max_length=64, db_index=True)
    object_repr = models.CharField(_("objet"), max_length=200)
    action = models.CharField(_("action"), max_length=10, choices=AuditAction.choices)
    changes = models.JSONField(_("modifications"), default=dict, blank=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    remote_addr = models.GenericIPAddressField(_("adresse IP"), null=True, blank=True)
    timestamp = models.DateTimeField(_("date"), default=timezone.now, db_index=True)

    class Meta:
        verbose_name = _("entrée du journal d'audit")
        verbose_name_plural = _("journal d'audit")
        ordering = ["-timestamp", "-id"]
        default_permissions = ("view",)
        indexes = [models.Index(fields=["content_type", "object_pk"], name="core_audit_target_idx")]

    def __str__(self) -> str:
        return f"{self.get_action_display()} — {self.object_repr}"
