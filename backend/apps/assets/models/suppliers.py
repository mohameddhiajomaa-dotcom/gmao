from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .assets import Asset


class AssetSupplierRole(models.TextChoices):
    """Rôles d'un tiers sur une machine ; constructeur et intégrateur sont sur la fiche."""

    AFTER_SALES = "AFTER_SALES", _("SAV")
    MAINTENANCE_CONTRACT = "MAINTENANCE_CONTRACT", _("Contrat de maintenance")
    AUTHORIZED_PROVIDER = "AUTHORIZED_PROVIDER", _("Prestataire habilité")


class AssetSupplier(BaseModel):
    """SAV, contrat de maintenance ou prestataire habilité d'une machine (SPEC 11.3)."""

    asset = models.ForeignKey(
        Asset, verbose_name=_("machine"), on_delete=models.CASCADE, related_name="suppliers"
    )
    company = models.ForeignKey(
        "core.Company",
        verbose_name=_("tiers"),
        on_delete=models.PROTECT,
        related_name="asset_links",
    )
    role = models.CharField(_("rôle"), max_length=30, choices=AssetSupplierRole.choices)
    contact = models.ForeignKey(
        "core.CompanyContact",
        verbose_name=_("contact"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("fournisseur de la machine")
        verbose_name_plural = _("fournisseurs de la machine")
        ordering = ["role", "company__name"]
        default_permissions = ()  # droits de la machine
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "company", "role"], name="assets_assetsupplier_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.company} ({self.get_role_display()})"
