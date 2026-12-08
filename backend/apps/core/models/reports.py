"""Rapports exportés (lot 25.2, SPEC 14, E80) : demandés à l'écran, produits en tâche de fond
avec les droits du demandeur, téléchargeables par lui seul, effacés après leur expiration."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .organisation import Organisation


class ReportFormat(models.TextChoices):
    PDF = "PDF", "PDF"
    XLSX = "XLSX", "Excel"


class ReportStatus(models.TextChoices):
    PENDING = "PENDING", _("En attente")
    RUNNING = "RUNNING", _("En cours")
    DONE = "DONE", _("Prêt")
    FAILED = "FAILED", _("Échec")
    EXPIRED = "EXPIRED", _("Expiré")


def report_path(instance, filename: str) -> str:
    return f"reports/{instance.organisation_id}/{instance.pk}/{filename}"


class ReportExport(BaseModel):
    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.CASCADE, related_name="+"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("demandé par"),
        on_delete=models.CASCADE,
        related_name="report_exports",
    )
    report_code = models.CharField(_("rapport"), max_length=40)
    params = models.JSONField(_("paramètres"), default=dict, blank=True)
    file_format = models.CharField(_("format"), max_length=4, choices=ReportFormat.choices)
    status = models.CharField(
        _("statut"), max_length=8, choices=ReportStatus.choices, default=ReportStatus.PENDING
    )
    file = models.FileField(_("fichier"), upload_to=report_path, max_length=255, blank=True)
    filename = models.CharField(_("nom du fichier"), max_length=150, blank=True)
    error = models.TextField(_("erreur"), blank=True)
    finished_at = models.DateTimeField(_("terminé le"), null=True, blank=True)
    expires_at = models.DateTimeField(_("expire le"), null=True, blank=True)

    class Meta:
        verbose_name = _("rapport exporté")
        verbose_name_plural = _("rapports exportés")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.report_code} ({self.file_format})"
