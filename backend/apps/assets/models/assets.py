from django.contrib.postgres.indexes import GinIndex
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel, VersionedModel
from apps.common.tree import TreeModel

from .classes import AssetClass, LifeUnit


class NodeType(models.TextChoices):
    MACHINE = "MACHINE", _("Machine")
    SUB_ASSEMBLY = "SUB_ASSEMBLY", _("Sous-ensemble")
    COMPONENT = "COMPONENT", _("Composant")


class AssetStatus(models.TextChoices):
    IN_SERVICE = "IN_SERVICE", _("En service")
    BROKEN_DOWN = "BROKEN_DOWN", _("En panne")
    IN_MAINTENANCE = "IN_MAINTENANCE", _("En maintenance")
    STOPPED = "STOPPED", _("À l'arrêt")
    DECOMMISSIONED = "DECOMMISSIONED", _("Réformé")


class Criticality(models.TextChoices):
    A = "A", "A"
    B = "B", "B"
    C = "C", "C"


def _amount(label):
    return models.DecimalField(label, max_digits=14, decimal_places=3, null=True, blank=True)


class Asset(BaseModel, SoftDeleteModel, VersionedModel, TreeModel):
    """Machine, sous-ensemble ou composant (D14, D16) : un arbre par machine."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="assets"
    )
    node_type = models.CharField(_("nature"), max_length=20, choices=NodeType.choices)
    location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("emplacement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assets",
        help_text=_("Machines seulement ; vide = machine non installée."),
    )
    asset_class = models.ForeignKey(
        AssetClass,
        verbose_name=_("famille ou type"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assets",
    )
    code = models.CharField(_("code"), max_length=40)
    name = models.CharField(_("désignation"), max_length=200)

    # Identification (SPEC 2.1)
    manufacturer = models.ForeignKey(
        "core.Company",
        verbose_name=_("constructeur ou fabricant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="manufactured_assets",
    )
    manufacturer_ref = models.CharField(_("référence fabricant"), max_length=100, blank=True)
    model = models.CharField(_("modèle"), max_length=100, blank=True)
    manufacture_year = models.PositiveSmallIntegerField(_("année"), null=True, blank=True)
    serial_number = models.CharField(_("n° de série"), max_length=100, blank=True)
    integrator = models.ForeignKey(
        "core.Company",
        verbose_name=_("intégrateur"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="integrated_assets",
    )

    # Caractéristiques
    supply_voltage_v = models.DecimalField(
        _("tension (V)"), max_digits=8, decimal_places=1, null=True, blank=True
    )
    installed_power_kw = models.DecimalField(
        _("puissance installée (kW)"), max_digits=10, decimal_places=2, null=True, blank=True
    )
    compressed_air_bar = models.DecimalField(
        _("air comprimé (bar)"),
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        help_text=_("Vide = pas d'air comprimé."),
    )
    water_required = models.BooleanField(_("eau"), default=False)
    length_mm = models.PositiveIntegerField(_("longueur (mm)"), null=True, blank=True)
    width_mm = models.PositiveIntegerField(_("largeur (mm)"), null=True, blank=True)
    height_mm = models.PositiveIntegerField(_("hauteur (mm)"), null=True, blank=True)
    weight_kg = models.DecimalField(
        _("poids (kg)"), max_digits=10, decimal_places=1, null=True, blank=True
    )
    nominal_rate_per_hour = models.DecimalField(
        _("cadence nominale (pièces/h)"), max_digits=10, decimal_places=1, null=True, blank=True
    )
    shifts_per_day = models.PositiveSmallIntegerField(
        _("postes par jour"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(4)],
    )
    annual_operating_hours = models.PositiveIntegerField(
        _("heures par an"), null=True, blank=True, validators=[MaxValueValidator(8784)]
    )

    # Gestion
    status = models.CharField(
        _("statut"), max_length=20, choices=AssetStatus.choices, default=AssetStatus.IN_SERVICE
    )
    status_reason = models.TextField(_("motif du statut"), blank=True)
    status_changed_at = models.DateTimeField(_("statut changé le"), null=True, blank=True)
    criticality = models.CharField(
        _("criticité"), max_length=1, choices=Criticality.choices, blank=True
    )
    criticality_score = models.DecimalField(
        _("note de criticité"), max_digits=4, decimal_places=2, null=True, blank=True
    )
    downtime_cost_per_hour = _amount(_("coût horaire d'arrêt"))
    acquisition_cost = _amount(_("coût d'acquisition"))
    replacement_value = _amount(_("valeur de remplacement"))
    purchase_date = models.DateField(_("date d'achat"), null=True, blank=True)
    commissioning_date = models.DateField(_("mise en service"), null=True, blank=True)
    installed_on = models.DateField(_("date de montage"), null=True, blank=True)
    warranty_end = models.DateField(_("fin de garantie"), null=True, blank=True)

    # Composants : durée de vie prévue (l'usage arrive avec les compteurs, phase 2B)
    expected_life_value = models.DecimalField(
        _("durée de vie prévue"), max_digits=12, decimal_places=1, null=True, blank=True
    )
    expected_life_unit = models.CharField(
        _("unité de durée de vie"), max_length=10, choices=LifeUnit.choices, blank=True
    )
    # Lot 15 (D17, règle 19) : usage depuis le montage, tiré des relevés de compteur.
    usage_since_install = models.DecimalField(
        _("usage depuis le montage"), max_digits=14, decimal_places=1, default=0
    )
    life_alert_pct = models.PositiveSmallIntegerField(
        _("seuil d'alerte de fin de vie (%)"), null=True, blank=True
    )
    life_alert_sent_at = models.DateTimeField(_("alerte de fin de vie"), null=True, blank=True)

    # Composants : article qui le remplace (lot 4.2) ; la pièce figure dans « Où utilisé ».
    spare_item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("pièce de remplacement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="spare_for",
    )

    attributes = models.JSONField(_("attributs"), default=dict, blank=True)
    # Bloc 3.3 (E59) : centre de coût de la machine, repris par ses OT pour l'imputation.
    cost_center = models.ForeignKey(
        "core.CostCenter",
        verbose_name=_("centre de coût"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assets",
    )

    # Modèle d'origine (copie figée, D15) : la machine garde le modèle et sa version.
    template = models.ForeignKey(
        "assets.MachineTemplate",
        verbose_name=_("modèle d'origine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="assets",
    )
    template_version = models.PositiveIntegerField(_("version du modèle"), null=True, blank=True)

    class Meta:
        verbose_name = _("machine ou composant")
        verbose_name_plural = _("machines et composants")
        ordering = ["code"]
        indexes = [
            models.Index(
                fields=["path"], name="assets_asset_path", opclasses=["varchar_pattern_ops"]
            ),
            models.Index(fields=["site", "node_type", "status"], name="assets_asset_site_type"),
            GinIndex(fields=["attributes"], name="assets_asset_attributes_gin"),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "site",
                condition=Q(deleted_at__isnull=True),
                name="assets_asset_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"
