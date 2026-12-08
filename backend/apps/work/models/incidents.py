"""Incidents et presque-accidents (SPEC 9.7, lot 23.2, E78) : déclarés lors des interventions
(ou hors OT), analysés puis clos. Aucune donnée médicale ni de blessure."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class IncidentType(models.TextChoices):
    NEAR_MISS = "NEAR_MISS", _("Presque-accident")
    INCIDENT = "INCIDENT", _("Incident")


class IncidentSeverity(models.TextChoices):
    LOW = "LOW", _("Faible")
    MEDIUM = "MEDIUM", _("Moyenne")
    HIGH = "HIGH", _("Élevée")


class IncidentStatus(models.TextChoices):
    OPEN = "OPEN", _("Ouvert")
    ANALYSED = "ANALYSED", _("Analysé")
    CLOSED = "CLOSED", _("Clos")


class SafetyIncident(BaseModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="safety_incidents",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    code = models.CharField(_("code"), max_length=30)
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="safety_incidents",
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("équipement"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="safety_incidents",
    )
    incident_type = models.CharField(_("type"), max_length=10, choices=IncidentType.choices)
    severity = models.CharField(_("gravité"), max_length=6, choices=IncidentSeverity.choices)
    occurred_at = models.DateTimeField(_("survenu le"))
    declared_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("déclaré par"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    involved = models.ManyToManyField(
        "people.Employee",
        verbose_name=_("personnes concernées"),
        blank=True,
        related_name="safety_incidents",
    )
    description = models.TextField(_("description (sans donnée médicale)"))
    immediate_actions = models.TextField(_("mesures immédiates"), blank=True)
    status = models.CharField(
        _("statut"), max_length=10, choices=IncidentStatus.choices, default=IncidentStatus.OPEN
    )
    causes = models.TextField(_("causes"), blank=True)
    corrective_actions = models.TextField(_("actions correctives"), blank=True)
    analysed_at = models.DateTimeField(_("analysé le"), null=True, blank=True)
    analysed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("analysé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    closed_at = models.DateTimeField(_("clos le"), null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("clos par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("incident de sécurité")
        verbose_name_plural = _("incidents de sécurité")
        ordering = ["-occurred_at"]
        constraints = [
            models.UniqueConstraint(fields=["organisation", "code"], name="work_incident_code_uniq")
        ]

    def __str__(self) -> str:
        return self.code
