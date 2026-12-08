"""Pondération des critères de classement des fournisseurs (AHP, lot 10.2), une par organisation."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class SupplierScoring(BaseModel):
    """Comparaisons par paires (échelle de Saaty), poids qui en découlent et ratio de cohérence."""

    organisation = models.OneToOneField(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="supplier_scoring",
    )
    comparisons = models.JSONField(_("comparaisons par paires"), default=dict, blank=True)
    weights = models.JSONField(_("poids"), default=dict, blank=True)
    consistency_ratio = models.DecimalField(
        _("ratio de cohérence"), max_digits=6, decimal_places=4, default=0
    )

    class Meta:
        verbose_name = _("pondération des fournisseurs")
        verbose_name_plural = _("pondérations des fournisseurs")

    def __str__(self) -> str:
        return str(self.organisation_id)
