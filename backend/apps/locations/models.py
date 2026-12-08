from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel
from apps.common.tree import TreeModel


class LocationType(models.TextChoices):
    BUILDING = "BUILDING", _("Bâtiment")
    FLOOR = "FLOOR", _("Niveau")
    ZONE = "ZONE", _("Zone ou atelier")
    LINE = "LINE", _("Ligne")
    POSITION = "POSITION", _("Poste")
    OTHER = "OTHER", _("Autre")


# Ordre imposé (SPEC 4.1) : site → bâtiment → niveau → zone ou atelier → ligne → poste.
# Un niveau peut être sauté ; « Autre » n'a pas de rang et se place partout.
RANKS: dict[str, int] = {
    LocationType.BUILDING: 1,
    LocationType.FLOOR: 2,
    LocationType.ZONE: 3,
    LocationType.LINE: 4,
    LocationType.POSITION: 5,
}


class Location(BaseModel, SoftDeleteModel, TreeModel):
    """Position fonctionnelle fixe ; les machines y sont installées (app `assets`)."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="locations"
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("désignation"), max_length=150)
    location_type = models.CharField(_("type"), max_length=20, choices=LocationType.choices)
    floor_number = models.SmallIntegerField(
        _("n° d'étage"), null=True, blank=True, help_text=_("Niveaux seulement : -1, 0, 1…")
    )
    description = models.TextField(_("description"), blank=True)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("emplacement")
        verbose_name_plural = _("emplacements")
        ordering = ["floor_number", "code"]
        indexes = [
            models.Index(
                fields=["path"], name="locations_location_path", opclasses=["varchar_pattern_ops"]
            ),
            models.Index(fields=["site", "location_type"], name="locations_location_site_type"),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "site",
                condition=Q(deleted_at__isnull=True),
                name="locations_location_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


# Plan d'usine (lot 19.1, D22, E72) : coordonnées en mètres depuis le coin haut-gauche de l'image.


class PlanStatus(models.TextChoices):
    READY = "READY", _("Prêt")
    CONVERTING = "CONVERTING", _("En conversion")
    FAILED = "FAILED", _("Échec de la conversion")


class FloorPlan(BaseModel, SoftDeleteModel):
    """Plan d'un bâtiment ou d'un niveau ; une seule version vivante par emplacement."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="floor_plans"
    )
    location = models.ForeignKey(
        Location,
        verbose_name=_("bâtiment ou niveau"),
        on_delete=models.PROTECT,
        related_name="floor_plans",
    )
    name = models.CharField(_("nom"), max_length=150)
    version = models.PositiveIntegerField(_("version"), default=1)
    status = models.CharField(
        _("état"), max_length=12, choices=PlanStatus.choices, default=PlanStatus.READY
    )
    status_message = models.CharField(_("message"), max_length=300, blank=True)
    image_document = models.ForeignKey(
        "core.Document",
        verbose_name=_("image affichée"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    source_document = models.ForeignKey(
        "core.Document",
        verbose_name=_("fichier d'origine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    width_px = models.PositiveIntegerField(_("largeur (px)"), null=True, blank=True)
    height_px = models.PositiveIntegerField(_("hauteur (px)"), null=True, blank=True)
    meters_per_pixel = models.DecimalField(
        _("mètres par pixel"), max_digits=12, decimal_places=6, null=True, blank=True
    )
    calibration = models.JSONField(_("calibrage"), default=dict, blank=True)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("plan d'usine")
        verbose_name_plural = _("plans d'usine")
        ordering = ["site__code", "location__path"]
        constraints = [
            models.UniqueConstraint(
                "location",
                condition=Q(deleted_at__isnull=True),
                name="locations_floorplan_location_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.name} (v{self.version})"

    @property
    def width_m(self):
        if self.meters_per_pixel is None or self.width_px is None:
            return None
        return self.width_px * self.meters_per_pixel

    @property
    def height_m(self):
        if self.meters_per_pixel is None or self.height_px is None:
            return None
        return self.height_px * self.meters_per_pixel

    @property
    def is_calibrated(self) -> bool:
        return self.meters_per_pixel is not None


class ZoneType(models.TextChoices):
    WORKSHOP = "WORKSHOP", _("Atelier")
    LINE = "LINE", _("Ligne")
    DANGER = "DANGER", _("Zone dangereuse")
    ATEX = "ATEX", _("Zone ATEX")
    STORAGE = "STORAGE", _("Stockage")
    OTHER = "OTHER", _("Autre")


class AtexZone(models.TextChoices):
    Z0 = "0", "0"
    Z1 = "1", "1"
    Z2 = "2", "2"
    Z20 = "20", "20"
    Z21 = "21", "21"
    Z22 = "22", "22"


class PlanZone(BaseModel):
    """Zone dessinée sur un plan : polygone en mètres."""

    floor_plan = models.ForeignKey(
        FloorPlan, verbose_name=_("plan"), on_delete=models.CASCADE, related_name="zones"
    )
    location = models.ForeignKey(
        Location,
        verbose_name=_("emplacement"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="plan_zones",
    )
    name = models.CharField(_("nom"), max_length=150)
    zone_type = models.CharField(_("type"), max_length=12, choices=ZoneType.choices)
    atex_zone = models.CharField(_("zone ATEX"), max_length=2, choices=AtexZone.choices, blank=True)
    polygon = models.JSONField(_("polygone"), default=list)
    color = models.CharField(_("couleur"), max_length=9, blank=True)

    class Meta:
        verbose_name = _("zone du plan")
        verbose_name_plural = _("zones du plan")
        ordering = ["name"]
        default_permissions = ()  # droits du plan

    def __str__(self) -> str:
        return self.name


class SafetyPointType(models.TextChoices):
    ELECTRICAL_ISOLATOR = "ELECTRICAL_ISOLATOR", _("Sectionneur")
    VALVE = "VALVE", _("Vanne")
    ELECTRICAL_CABINET = "ELECTRICAL_CABINET", _("Armoire électrique")
    FIRE_EXTINGUISHER = "FIRE_EXTINGUISHER", _("Extincteur")
    EMERGENCY_SHOWER = "EMERGENCY_SHOWER", _("Douche de sécurité")
    FIRST_AID = "FIRST_AID", _("Secours")
    ASSEMBLY_POINT = "ASSEMBLY_POINT", _("Point de rassemblement")
    OTHER = "OTHER", _("Autre")


# Points qui consignent une énergie (LOTO) : reliés aux points de consignation des machines.
ISOLATION_TYPES = (SafetyPointType.ELECTRICAL_ISOLATOR, SafetyPointType.VALVE)


class EnergyType(models.TextChoices):
    """Mêmes valeurs que les énergies de la consignation (`work.EnergyType`)."""

    ELECTRICAL = "ELECTRICAL", _("Électrique")
    PNEUMATIC = "PNEUMATIC", _("Pneumatique")
    HYDRAULIC = "HYDRAULIC", _("Hydraulique")
    MECHANICAL = "MECHANICAL", _("Mécanique")
    THERMAL = "THERMAL", _("Thermique")
    OTHER = "OTHER", _("Autre")


class SafetyPoint(BaseModel, SoftDeleteModel):
    """Point de sécurité ou de consignation localisé sur un plan."""

    floor_plan = models.ForeignKey(
        FloorPlan, verbose_name=_("plan"), on_delete=models.CASCADE, related_name="safety_points"
    )
    code = models.CharField(_("code"), max_length=30)
    label = models.CharField(_("libellé"), max_length=150)
    point_type = models.CharField(_("type"), max_length=24, choices=SafetyPointType.choices)
    energy_type = models.CharField(
        _("énergie"), max_length=12, choices=EnergyType.choices, blank=True
    )
    x_m = models.DecimalField(_("x (m)"), max_digits=9, decimal_places=3)
    y_m = models.DecimalField(_("y (m)"), max_digits=9, decimal_places=3)

    class Meta:
        verbose_name = _("point de sécurité")
        verbose_name_plural = _("points de sécurité")
        ordering = ["code"]
        default_permissions = ()  # droits du plan
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "floor_plan",
                condition=Q(deleted_at__isnull=True),
                name="locations_safetypoint_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.label}"
