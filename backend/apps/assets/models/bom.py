from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class BomSource(models.TextChoices):
    MANUAL = "MANUAL", _("Saisie")
    IMPORT = "IMPORT", _("Import")
    TEMPLATE = "TEMPLATE", _("Modèle")


class BomRowKind(models.TextChoices):
    """Nature d'une ligne de « pièces de rechange » ou de « où utilisé »."""

    BOM = "BOM", _("Nomenclature")
    SPARE = "SPARE", _("Pièce de remplacement")


class BomLine(BaseModel):
    """Nomenclature (SPEC 10.2) : un article installé sur une machine ou un composant."""

    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine ou composant"),
        on_delete=models.CASCADE,
        related_name="bom_lines",
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        related_name="bom_lines",
    )
    installed_quantity = models.DecimalField(
        _("quantité installée"), max_digits=12, decimal_places=3
    )
    position_ref = models.CharField(_("repère"), max_length=30, blank=True)
    source = models.CharField(
        _("origine"), max_length=10, choices=BomSource.choices, default=BomSource.MANUAL
    )
    notes = models.TextField(_("remarques"), blank=True)

    class Meta:
        verbose_name = _("ligne de nomenclature")
        verbose_name_plural = _("lignes de nomenclature")
        ordering = ["position_ref", "created_at"]
        default_permissions = ("add", "change", "delete")  # lecture : la machine et le catalogue
        constraints = [
            models.UniqueConstraint(
                fields=["asset", "item", "position_ref"], name="assets_bomline_position_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.asset_id} · {self.item_id} × {self.installed_quantity}"


class TemplateBomLine(BaseModel):
    """Nomenclature d'un modèle de machine, copiée sur chaque machine créée (SPEC § 4)."""

    template = models.ForeignKey(
        "assets.MachineTemplate",
        verbose_name=_("modèle"),
        on_delete=models.CASCADE,
        related_name="bom_lines",
    )
    node = models.ForeignKey(
        "assets.TemplateNode",
        verbose_name=_("nœud"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="bom_lines",
        help_text=_("Vide : niveau machine."),
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        related_name="template_bom_lines",
    )
    installed_quantity = models.DecimalField(
        _("quantité installée"), max_digits=12, decimal_places=3
    )
    position_ref = models.CharField(_("repère"), max_length=30, blank=True)

    class Meta:
        verbose_name = _("ligne de nomenclature de modèle")
        verbose_name_plural = _("lignes de nomenclature de modèle")
        ordering = ["position_ref", "created_at"]
        default_permissions = ()  # droits du modèle
        constraints = [
            models.UniqueConstraint(
                fields=["template", "node", "item", "position_ref"],
                nulls_distinct=False,
                name="assets_templatebomline_position_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.template_id} · {self.item_id} × {self.installed_quantity}"
