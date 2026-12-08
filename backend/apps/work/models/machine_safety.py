"""Sécurité d'une machine (bloc 3.1, E57) : risques, EPI, habilitations, permis et points de
consignation, définis une fois sur la machine et recopiés dans chaque nouvel OT."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .safety import EnergyType, PermitType


class MachineSafetyProfile(BaseModel):
    asset = models.OneToOneField(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.CASCADE,
        related_name="safety_profile",
    )
    hazards = models.ManyToManyField(
        "core.LookupValue",
        verbose_name=_("risques"),
        blank=True,
        related_name="+",
        limit_choices_to={"domain": "hazard"},
    )
    hazard_notes = models.TextField(_("précisions sur les risques"), blank=True)
    ppe = models.ManyToManyField(
        "core.LookupValue",
        verbose_name=_("EPI obligatoires"),
        blank=True,
        related_name="+",
        limit_choices_to={"domain": "ppe"},
    )
    required_certifications = models.ManyToManyField(
        "people.CertificationType",
        verbose_name=_("habilitations exigées"),
        blank=True,
        related_name="+",
    )
    requires_permit = models.BooleanField(_("permis de travail exigé"), default=False)
    permit_type = models.CharField(
        _("type de permis"), max_length=20, choices=PermitType.choices, blank=True
    )

    class Meta:
        verbose_name = _("sécurité de la machine")
        verbose_name_plural = _("sécurité des machines")

    def __str__(self) -> str:
        return f"Sécurité {self.asset_id}"


class MachineIsolationPoint(BaseModel):
    profile = models.ForeignKey(
        MachineSafetyProfile,
        verbose_name=_("sécurité de la machine"),
        on_delete=models.CASCADE,
        related_name="isolation_points",
    )
    sequence = models.PositiveIntegerField(_("ordre"))
    energy_type = models.CharField(
        _("énergie"), max_length=20, choices=EnergyType.choices, default=EnergyType.ELECTRICAL
    )
    isolation_point = models.CharField(_("point d'isolement"), max_length=200)
    instruction = models.TextField(_("consigne"), blank=True)
    # Lot 19.1 (E72) : sectionneur ou vanne localisé sur le plan d'usine.
    safety_point = models.ForeignKey(
        "locations.SafetyPoint",
        verbose_name=_("point sur le plan"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="machine_isolations",
    )

    class Meta:
        verbose_name = _("point de consignation")
        verbose_name_plural = _("points de consignation")
        ordering = ["sequence"]
