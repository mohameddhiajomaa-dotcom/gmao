from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel, uuid7

from .organisation import Organisation, Site


class DocumentKind(models.TextChoices):
    PHOTO = "PHOTO", _("Photo")
    PHOTO_BEFORE = "PHOTO_BEFORE", _("Photo avant")
    PHOTO_AFTER = "PHOTO_AFTER", _("Photo après")
    NAMEPLATE = "NAMEPLATE", _("Plaque signalétique")
    MANUAL = "MANUAL", _("Notice")
    ELECTRICAL_DIAGRAM = "ELECTRICAL_DIAGRAM", _("Schéma électrique")
    PNEUMATIC_DIAGRAM = "PNEUMATIC_DIAGRAM", _("Schéma pneumatique")
    HYDRAULIC_DIAGRAM = "HYDRAULIC_DIAGRAM", _("Schéma hydraulique")
    DRAWING = "DRAWING", _("Plan")
    CE_CERTIFICATE = "CE_CERTIFICATE", _("Certificat CE")
    RISK_ASSESSMENT = "RISK_ASSESSMENT", _("Analyse des risques")
    DATASHEET = "DATASHEET", _("Fiche technique")
    CATALOGUE = "CATALOGUE", _("Catalogue")
    CONTRACT = "CONTRACT", _("Contrat")
    CERTIFICATE = "CERTIFICATE", _("Certificat")
    PLC_BACKUP = "PLC_BACKUP", _("Sauvegarde automate")
    FLOOR_PLAN = "FLOOR_PLAN", _("Plan d'usine")
    SIGNATURE = "SIGNATURE", _("Signature")
    OTHER = "OTHER", _("Autre")


def document_path(instance, filename: str) -> str:
    """Nom régénéré : jamais celui fourni par l'utilisateur (01-architecture § 3)."""
    extension = getattr(instance, "_extension", "bin")
    now = timezone.now()
    return f"documents/{now:%Y}/{now:%m}/{uuid7()}.{extension}"


class Document(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.PROTECT, related_name="+"
    )
    site = models.ForeignKey(
        Site,
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    content_type = models.ForeignKey(
        "contenttypes.ContentType", verbose_name=_("type d'objet"), on_delete=models.PROTECT
    )
    object_id = models.UUIDField(_("objet"))
    kind = models.CharField(_("type"), max_length=30, choices=DocumentKind.choices)
    title = models.CharField(_("titre"), max_length=200)
    file = models.FileField(_("fichier"), upload_to=document_path, max_length=255)
    original_name = models.CharField(_("nom d'origine"), max_length=255)
    mime_type = models.CharField(_("type MIME"), max_length=100)
    size_bytes = models.PositiveBigIntegerField(_("taille (octets)"))
    document_date = models.DateField(_("date du document"), null=True, blank=True)

    class Meta:
        verbose_name = _("document")
        verbose_name_plural = _("documents")
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["content_type", "object_id"], name="core_document_target_idx")
        ]

    def __str__(self) -> str:
        return self.title
