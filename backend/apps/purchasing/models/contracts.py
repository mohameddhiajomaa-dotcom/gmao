"""Contrats de maintenance, de sous-traitance et garanties (SPEC 11.3, lot 9)."""

from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class ContractType(models.TextChoices):
    MAINTENANCE = "MAINTENANCE", _("Maintenance")
    SUBCONTRACTING = "SUBCONTRACTING", _("Sous-traitance")
    SERVICE = "SERVICE", _("Prestation")
    WARRANTY = "WARRANTY", _("Garantie")


class Contract(BaseModel, SoftDeleteModel):
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="contracts"
    )
    company = models.ForeignKey(
        "core.Company", verbose_name=_("tiers"), on_delete=models.PROTECT, related_name="contracts"
    )
    code = models.CharField(_("référence"), max_length=40)
    contract_type = models.CharField(_("type"), max_length=20, choices=ContractType.choices)
    title = models.CharField(_("objet"), max_length=200)
    starts_on = models.DateField(_("début"))
    ends_on = models.DateField(_("échéance"))
    amount = models.DecimalField(
        _("montant (TND)"), max_digits=16, decimal_places=3, null=True, blank=True
    )
    notice_days = models.PositiveSmallIntegerField(_("préavis d'alerte (jours)"), default=30)
    assets = models.ManyToManyField(
        "assets.Asset", verbose_name=_("machines couvertes"), blank=True, related_name="contracts"
    )
    alerted_on = models.DateField(_("alerte envoyée le"), null=True, blank=True)

    class Meta:
        verbose_name = _("contrat")
        verbose_name_plural = _("contrats")
        ordering = ["ends_on", "code"]
        constraints = [
            models.UniqueConstraint(
                "site",
                Upper("code"),
                condition=Q(deleted_at__isnull=True),
                name="uniq_contract_code_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.title}"
