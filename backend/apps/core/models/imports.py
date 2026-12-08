from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, uuid7

from .organisation import Organisation


class ImportStatus(models.TextChoices):
    PENDING = "PENDING", _("En attente")
    RUNNING = "RUNNING", _("En cours")
    DONE = "DONE", _("Terminé")
    FAILED = "FAILED", _("Échec")


def import_path(instance, filename: str) -> str:
    extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else "bin"
    now = timezone.now()
    return f"imports/{now:%Y}/{now:%m}/{uuid7()}.{extension}"


class ImportJob(BaseModel):
    """Import d'un fichier Excel ou CSV, traité en tâche de fond, avec rapport d'erreurs."""

    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.CASCADE, related_name="+"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("lancé par"),
        on_delete=models.CASCADE,
        related_name="import_jobs",
    )
    resource = models.CharField(_("données"), max_length=50)
    file = models.FileField(_("fichier"), upload_to=import_path, max_length=255)
    original_name = models.CharField(_("nom d'origine"), max_length=255)
    status = models.CharField(
        _("statut"), max_length=10, choices=ImportStatus.choices, default=ImportStatus.PENDING
    )
    rows_total = models.PositiveIntegerField(_("lignes"), default=0)
    rows_ok = models.PositiveIntegerField(_("lignes importées"), default=0)
    errors = models.JSONField(_("erreurs"), default=list, blank=True)
    finished_at = models.DateTimeField(_("terminé le"), null=True, blank=True)

    class Meta:
        verbose_name = _("import")
        verbose_name_plural = _("imports")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.resource} — {self.original_name}"
