from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.attributes import AttributeDataType
from apps.common.models import BaseModel, SoftDeleteModel


class TechnicalFamily(models.TextChoices):
    """Les sept familles de la SPEC (10.1)."""

    MECHANICAL = "MECHANICAL", _("Mécanique")
    ELECTRICAL = "ELECTRICAL", _("Électrique")
    ELECTRONIC = "ELECTRONIC", _("Électronique")
    PNEUMATIC = "PNEUMATIC", _("Pneumatique")
    HYDRAULIC = "HYDRAULIC", _("Hydraulique")
    CONSUMABLE = "CONSUMABLE", _("Consommable")
    TOOLING = "TOOLING", _("Outillage")


class ItemCategory(BaseModel, SoftDeleteModel):
    """Famille (sans parent) ou sous-famille (sous une famille) d'articles : deux niveaux."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="item_categories",
    )
    parent = models.ForeignKey(
        "self",
        verbose_name=_("famille"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    code = models.CharField(_("code"), max_length=10)
    name = models.CharField(_("nom"), max_length=150)
    technical_family = models.CharField(
        _("famille technique"), max_length=20, choices=TechnicalFamily.choices, blank=True
    )
    designation_template = models.CharField(_("gabarit de désignation"), max_length=200, blank=True)

    class Meta:
        verbose_name = _("famille d'articles")
        verbose_name_plural = _("familles d'articles")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "parent", "code"],
                condition=Q(deleted_at__isnull=True),
                nulls_distinct=False,
                name="inventory_itemcategory_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.full_code} — {self.name}"

    @property
    def is_family(self) -> bool:
        return self.parent_id is None

    @property
    def full_code(self) -> str:
        """`MEC` pour une famille, `MEC-ROU` pour une sous-famille."""
        if self.parent_id is None:
            return self.code
        return f"{self.parent.code}-{self.code}"


class ItemCategoryAttribute(BaseModel):
    """Caractéristique technique d'une famille ou d'une sous-famille d'articles (SPEC 10.1)."""

    category = models.ForeignKey(
        ItemCategory,
        verbose_name=_("famille"),
        on_delete=models.CASCADE,
        related_name="attributes",
    )
    code = models.CharField(_("code"), max_length=40)
    label = models.CharField(_("libellé"), max_length=100)
    data_type = models.CharField(
        _("type de donnée"), max_length=10, choices=AttributeDataType.choices
    )
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    choices = ArrayField(
        models.CharField(max_length=100), verbose_name=_("choix"), default=list, blank=True
    )
    required = models.BooleanField(_("obligatoire"), default=False)
    rank = models.PositiveIntegerField(_("rang"), default=0)
    in_designation = models.BooleanField(_("dans la désignation"), default=False)

    class Meta:
        verbose_name = _("caractéristique")
        verbose_name_plural = _("caractéristiques")
        ordering = ["rank", "code"]
        default_permissions = ()  # droits de la famille
        constraints = [
            models.UniqueConstraint(
                fields=["category", "code"], name="inventory_itemcategoryattribute_code_uniq"
            )
        ]

    def __str__(self) -> str:
        return self.label
