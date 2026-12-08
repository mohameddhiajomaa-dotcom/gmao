from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class PermitType(models.TextChoices):
    HOT_WORK = "HOT_WORK", _("Permis de feu")
    CONFINED_SPACE = "CONFINED_SPACE", _("Espace confiné")
    ELECTRICAL = "ELECTRICAL", _("Travaux électriques")
    HEIGHT = "HEIGHT", _("Travail en hauteur")
    OTHER = "OTHER", _("Autre")


class PermitStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    ISSUED = "ISSUED", _("Délivré")
    CLOSED = "CLOSED", _("Fermé")


class WorkPermit(BaseModel):
    """Permis de travail d'un OT (SPEC 6)."""

    work_order = models.ForeignKey(
        "work.WorkOrder", verbose_name=_("OT"), on_delete=models.CASCADE, related_name="permits"
    )
    permit_type = models.CharField(_("type"), max_length=20, choices=PermitType.choices)
    number = models.CharField(_("numéro"), max_length=50, blank=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("délivré par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    issued_at = models.DateTimeField(_("délivré le"), null=True, blank=True)
    valid_from = models.DateTimeField(_("valide du"), null=True, blank=True)
    valid_to = models.DateTimeField(_("valide jusqu'au"), null=True, blank=True)
    status = models.CharField(
        _("statut"), max_length=10, choices=PermitStatus.choices, default=PermitStatus.DRAFT
    )
    conditions = models.TextField(_("conditions"), blank=True)

    class Meta:
        verbose_name = _("permis de travail")
        verbose_name_plural = _("permis de travail")
        ordering = ["created_at"]
        permissions = [("issue_workpermit", _("Délivrer un permis de travail"))]

    def __str__(self) -> str:
        return f"{self.get_permit_type_display()} {self.number}".strip()

    @property
    def is_valid_now(self) -> bool:
        now = timezone.now()
        return (
            self.status == PermitStatus.ISSUED
            and self.valid_from is not None
            and self.valid_to is not None
            and self.valid_from <= now <= self.valid_to
        )


class LotoPhase(models.TextChoices):
    LOCK = "LOCK", _("Consignation")
    UNLOCK = "UNLOCK", _("Déconsignation")


class EnergyType(models.TextChoices):
    ELECTRICAL = "ELECTRICAL", _("Électrique")
    PNEUMATIC = "PNEUMATIC", _("Pneumatique")
    HYDRAULIC = "HYDRAULIC", _("Hydraulique")
    MECHANICAL = "MECHANICAL", _("Mécanique")
    THERMAL = "THERMAL", _("Thermique")
    OTHER = "OTHER", _("Autre")


class LotoStep(BaseModel):
    """Étape de consignation ou de déconsignation (LOTO, SPEC 6)."""

    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="loto_steps",
    )
    phase = models.CharField(_("phase"), max_length=10, choices=LotoPhase.choices)
    sequence = models.PositiveIntegerField(_("ordre"))
    isolation_point = models.CharField(_("point d'isolement"), max_length=200)
    energy_type = models.CharField(
        _("énergie"), max_length=20, choices=EnergyType.choices, default=EnergyType.ELECTRICAL
    )
    instruction = models.TextField(_("consigne"), blank=True)
    # Lot 19.1 (E72) : recopié du point de consignation de la machine.
    safety_point = models.ForeignKey(
        "locations.SafetyPoint",
        verbose_name=_("point sur le plan"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    done_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("fait par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    done_at = models.DateTimeField(_("fait le"), null=True, blank=True)
    verified_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("vérifié par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    verified_at = models.DateTimeField(_("vérifié le"), null=True, blank=True)

    class Meta:
        verbose_name = _("étape LOTO")
        verbose_name_plural = _("étapes LOTO")
        ordering = ["phase", "sequence"]

    def __str__(self) -> str:
        return f"{self.get_phase_display()} {self.sequence} · {self.isolation_point}"
