from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class Urgency(models.TextChoices):
    LOW = "LOW", _("Basse")
    NORMAL = "NORMAL", _("Normale")
    URGENT = "URGENT", _("Urgente")


class RequestStatus(models.TextChoices):
    SUBMITTED = "SUBMITTED", _("Soumise")
    REJECTED = "REJECTED", _("Rejetée")
    MERGED = "MERGED", _("Fusionnée")
    CONVERTED = "CONVERTED", _("Convertie en OT")
    RESOLVED = "RESOLVED", _("Résolue")
    CANCELLED = "CANCELLED", _("Annulée")


class RequestSource(models.TextChoices):
    WEB = "WEB", _("Web")
    QR = "QR", _("QR code")
    MOBILE = "MOBILE", _("Application terrain")
    SENSOR = "SENSOR", _("Surveillance")


class AlertMode(models.TextChoices):
    """Qui une DI urgente a prévenu (règle 16, lot 13.2)."""

    ON_SHIFT = "ON_SHIFT", _("Équipe en poste")
    ON_CALL = "ON_CALL", _("Astreinte")
    MANAGERS = "MANAGERS", _("Responsables du site")


class WorkRequest(BaseModel, SoftDeleteModel):
    """Demande d'intervention (SPEC 5) : signalée par n'importe qui, triée par le responsable."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="work_requests",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="work_requests"
    )
    code = models.CharField(_("code"), max_length=30)
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_requests",
    )
    location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("emplacement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="work_requests",
    )
    title = models.CharField(_("titre"), max_length=200)
    description = models.TextField(_("description"), blank=True)
    urgency = models.CharField(
        _("urgence"), max_length=10, choices=Urgency.choices, default=Urgency.NORMAL
    )
    production_stopped = models.BooleanField(_("arrêt de production"), default=False)
    # Bloc 1 : symptôme observé par le demandeur (liste « symptom »), facultatif.
    symptom = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("symptôme"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    status = models.CharField(
        _("statut"),
        max_length=20,
        choices=RequestStatus.choices,
        default=RequestStatus.SUBMITTED,
        db_index=True,
    )
    source = models.CharField(
        _("origine"), max_length=10, choices=RequestSource.choices, default=RequestSource.WEB
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("demandeur"),
        on_delete=models.PROTECT,
        related_name="work_requests",
    )
    requested_at = models.DateTimeField(_("demandée le"), db_index=True)
    triaged_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("triée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    triaged_at = models.DateTimeField(_("triée le"), null=True, blank=True)
    rejection_reason = models.TextField(_("motif du rejet"), blank=True)
    merged_into = models.ForeignKey(
        "self",
        verbose_name=_("fusionnée dans"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="merged_requests",
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="work_requests",
    )
    # Règle 16 (lot 13.2) : qui la DI urgente a prévenu.
    alert_mode = models.CharField(_("alerte"), max_length=10, choices=AlertMode.choices, blank=True)
    alert_employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne d'astreinte prévenue"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    alert_phone = models.CharField(_("téléphone de l'astreinte"), max_length=30, blank=True)

    class Meta:
        verbose_name = _("demande d'intervention")
        verbose_name_plural = _("demandes d'intervention")
        ordering = ["-requested_at"]
        permissions = [
            ("view_own_workrequest", _("Voir ses demandes")),
            ("triage_workrequest", _("Trier les demandes")),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(deleted_at__isnull=True),
                name="work_request_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.title}"
