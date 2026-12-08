from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

from .classes import AssetClass, LifeUnit


class TemplateStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    ACTIVE = "ACTIVE", _("Actif")
    OBSOLETE = "OBSOLETE", _("Obsolète")


class TemplateNodeType(models.TextChoices):
    SUB_ASSEMBLY = "SUB_ASSEMBLY", _("Sous-ensemble")
    COMPONENT = "COMPONENT", _("Composant")


# Caractéristiques de la machine reprises du modèle (valeurs par défaut).
TEMPLATE_DEFAULT_FIELDS = (
    "supply_voltage_v",
    "installed_power_kw",
    "compressed_air_bar",
    "water_required",
    "length_mm",
    "width_mm",
    "height_mm",
    "weight_kg",
    "nominal_rate_per_hour",
    "shifts_per_day",
    "annual_operating_hours",
    "downtime_cost_per_hour",
    "replacement_value",
)


class MachineTemplate(BaseModel, SoftDeleteModel):
    """Modèle de machine (SPEC 2.2) : famille, caractéristiques et arbre des composants.

    Une machine créée depuis un modèle en est une copie figée (D15). Un modèle ne se modifie
    qu'en brouillon ; « Activer » rend la version précédente du même code obsolète.
    """

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="machine_templates",
    )
    asset_class = models.ForeignKey(
        AssetClass,
        verbose_name=_("famille"),
        on_delete=models.PROTECT,
        related_name="machine_templates",
    )
    code = models.CharField(_("code"), max_length=40)
    name = models.CharField(_("désignation"), max_length=200)
    manufacturer = models.ForeignKey(
        "core.Company",
        verbose_name=_("constructeur"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="machine_templates",
    )
    model = models.CharField(_("modèle"), max_length=100, blank=True)
    version = models.PositiveIntegerField(_("version"), default=1)
    status = models.CharField(
        _("statut"), max_length=10, choices=TemplateStatus.choices, default=TemplateStatus.DRAFT
    )
    machine_defaults = models.JSONField(_("caractéristiques par défaut"), default=dict, blank=True)
    attributes = models.JSONField(_("attributs"), default=dict, blank=True)
    description = models.TextField(_("description"), blank=True)

    class Meta:
        verbose_name = _("modèle de machine")
        verbose_name_plural = _("modèles de machine")
        ordering = ["code", "-version"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                "version",
                condition=Q(deleted_at__isnull=True),
                name="assets_machinetemplate_version_uniq",
            ),
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                condition=Q(deleted_at__isnull=True, status="ACTIVE"),
                name="assets_machinetemplate_one_active",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} v{self.version} — {self.name}"


class TemplateNode(BaseModel):
    """Sous-ensemble ou composant d'un modèle ; son code = code de la machine + suffixe."""

    template = models.ForeignKey(
        MachineTemplate, verbose_name=_("modèle"), on_delete=models.CASCADE, related_name="nodes"
    )
    parent = models.ForeignKey(
        "self",
        verbose_name=_("parent"),
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="children",
    )
    sequence = models.PositiveIntegerField(_("ordre"), default=0)
    code_suffix = models.CharField(_("suffixe de code"), max_length=30)
    name = models.CharField(_("désignation"), max_length=200)
    node_type = models.CharField(_("nature"), max_length=20, choices=TemplateNodeType.choices)
    asset_class = models.ForeignKey(
        AssetClass,
        verbose_name=_("type de composant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="template_nodes",
    )
    manufacturer = models.ForeignKey(
        "core.Company",
        verbose_name=_("fabricant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    manufacturer_ref = models.CharField(_("référence fabricant"), max_length=100, blank=True)
    expected_life_value = models.DecimalField(
        _("durée de vie prévue"), max_digits=12, decimal_places=1, null=True, blank=True
    )
    expected_life_unit = models.CharField(
        _("unité de durée de vie"), max_length=10, choices=LifeUnit.choices, blank=True
    )
    spare_item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("pièce de remplacement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="template_spare_for",
    )
    attributes = models.JSONField(_("attributs"), default=dict, blank=True)

    class Meta:
        verbose_name = _("nœud de modèle")
        verbose_name_plural = _("nœuds de modèle")
        ordering = ["sequence", "code_suffix"]
        default_permissions = ()  # droits du modèle
        constraints = [
            models.UniqueConstraint(
                Upper("code_suffix"), "template", name="assets_templatenode_suffix_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.code_suffix} — {self.name}"
