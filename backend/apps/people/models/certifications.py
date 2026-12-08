"""Habilitations et aptitude médicale (lot 14.2, SPEC 9.5)."""

from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


def default_alert_days() -> list[int]:
    return [60, 30]


class CertificationCategory(models.TextChoices):
    ELECTRICAL = "ELECTRICAL", _("Électrique")
    VEHICLE = "VEHICLE", _("Conduite d'engins")
    HEIGHT = "HEIGHT", _("Travail en hauteur")
    ATEX = "ATEX", _("ATEX")
    FIRST_AID = "FIRST_AID", _("Secourisme")
    HOT_WORK = "HOT_WORK", _("Permis de feu")
    OTHER = "OTHER", _("Autre")


class CertificationType(BaseModel, SoftDeleteModel):
    """Type d'habilitation paramétrable (B1V, BR, CACES, ATEX…)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="certification_types",
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)
    category = models.CharField(
        _("catégorie"), max_length=12, choices=CertificationCategory.choices
    )
    standard_ref = models.CharField(_("référence"), max_length=100, blank=True)
    validity_months = models.PositiveSmallIntegerField(_("validité (mois)"), null=True, blank=True)
    alert_days = models.JSONField(_("alertes (jours avant)"), default=default_alert_days)

    class Meta:
        verbose_name = _("type d'habilitation")
        verbose_name_plural = _("types d'habilitation")
        ordering = ["category", "code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                condition=Q(deleted_at__isnull=True),
                name="people_certificationtype_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Certification(BaseModel, SoftDeleteModel):
    """Habilitation d'une personne ; le justificatif scanné est un document joint."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="certifications",
    )
    certification_type = models.ForeignKey(
        CertificationType,
        verbose_name=_("type"),
        on_delete=models.PROTECT,
        related_name="certifications",
    )
    number = models.CharField(_("numéro"), max_length=50, blank=True)
    obtained_on = models.DateField(_("obtenue le"))
    expires_on = models.DateField(_("expire le"), null=True, blank=True, db_index=True)
    issuing_body = models.CharField(_("organisme"), max_length=150, blank=True)
    alerts_sent = models.JSONField(_("alertes envoyées"), default=list, blank=True)

    class Meta:
        verbose_name = _("habilitation")
        verbose_name_plural = _("habilitations")
        ordering = ["expires_on"]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.certification_type_id}"


class FitnessStatus(models.TextChoices):
    FIT = "FIT", _("Apte")
    FIT_WITH_RESTRICTIONS = "FIT_WITH_RESTRICTIONS", _("Apte avec restrictions")
    UNFIT = "UNFIT", _("Inapte")


class MedicalFitness(BaseModel):
    """Aptitude médicale : statut et date de validité seulement (SPEC 9.5). Donnée sensible :
    hors du journal d'audit général, chaque accès va au journal des accès (E31)."""

    employee = models.OneToOneField(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="medical_fitness",
    )
    status = models.CharField(_("statut"), max_length=24, choices=FitnessStatus.choices)
    valid_until = models.DateField(_("valable jusqu'au"), null=True, blank=True)
    alerts_sent = models.JSONField(_("alertes envoyées"), default=list, blank=True)

    class Meta:
        verbose_name = _("aptitude médicale")
        verbose_name_plural = _("aptitudes médicales")

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.status}"
