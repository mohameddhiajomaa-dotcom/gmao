from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.attributes import AttributeDataType  # partagé, réexporté par apps.assets.models
from apps.common.models import BaseModel, SoftDeleteModel


class AssetClassKind(models.TextChoices):
    MACHINE_FAMILY = "MACHINE_FAMILY", _("Famille de machines")
    COMPONENT_TYPE = "COMPONENT_TYPE", _("Type de composant")


class LifeUnit(models.TextChoices):
    HOURS = "HOURS", _("Heures")
    CYCLES = "CYCLES", _("Cycles")


class AssetClass(BaseModel, SoftDeleteModel):
    """Famille de machines (presse, robot…) ou type de composant (moteur, roulement…)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="asset_classes",
    )
    kind = models.CharField(_("genre"), max_length=20, choices=AssetClassKind.choices)
    parent = models.ForeignKey(
        "self",
        verbose_name=_("famille parente"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=150)
    description = models.TextField(_("description"), blank=True)
    default_life_value = models.DecimalField(
        _("durée de vie par défaut"), max_digits=12, decimal_places=1, null=True, blank=True
    )
    default_life_unit = models.CharField(
        _("unité de durée de vie"), max_length=10, choices=LifeUnit.choices, blank=True
    )

    class Meta:
        verbose_name = _("famille ou type")
        verbose_name_plural = _("familles et types")
        ordering = ["kind", "code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                "kind",
                condition=Q(deleted_at__isnull=True),
                name="assets_assetclass_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class AssetClassAttribute(BaseModel):
    """Attribut technique dynamique d'une famille ou d'un type (SPEC 2.1)."""

    asset_class = models.ForeignKey(
        AssetClass,
        verbose_name=_("famille ou type"),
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

    class Meta:
        verbose_name = _("attribut")
        verbose_name_plural = _("attributs")
        ordering = ["rank", "code"]
        default_permissions = ()  # droits de la famille
        constraints = [
            models.UniqueConstraint(
                fields=["asset_class", "code"], name="assets_assetclassattribute_code_uniq"
            )
        ]

    def __str__(self) -> str:
        return self.label
