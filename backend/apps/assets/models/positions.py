from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .assets import Asset


class AssetPosition(BaseModel):
    """Position d'une machine sur un plan d'usine (règle 6) : une ligne par placement ;
    `valid_to` vide = position actuelle. Coordonnées en mètres depuis le coin haut-gauche."""

    asset = models.ForeignKey(
        Asset, verbose_name=_("machine"), on_delete=models.CASCADE, related_name="positions"
    )
    floor_plan = models.ForeignKey(
        "locations.FloorPlan",
        verbose_name=_("plan"),
        on_delete=models.CASCADE,
        related_name="asset_positions",
    )
    x_m = models.DecimalField(_("x (m)"), max_digits=9, decimal_places=3)
    y_m = models.DecimalField(_("y (m)"), max_digits=9, decimal_places=3)
    rotation_deg = models.PositiveSmallIntegerField(
        _("rotation (°)"), default=0, validators=[MaxValueValidator(359)]
    )
    width_m = models.DecimalField(
        _("largeur (m)"),
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    depth_m = models.DecimalField(
        _("profondeur (m)"),
        max_digits=7,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    valid_from = models.DateTimeField(_("depuis"), default=timezone.now)
    valid_to = models.DateTimeField(_("jusqu'au"), null=True, blank=True)
    moved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("placé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reason = models.TextField(_("motif"), blank=True)

    class Meta:
        verbose_name = _("position sur le plan")
        verbose_name_plural = _("positions sur le plan")
        ordering = ["-valid_from"]
        default_permissions = ()  # droits du plan
        constraints = [
            models.UniqueConstraint(
                "asset", condition=Q(valid_to__isnull=True), name="assets_position_current_uniq"
            )
        ]
        indexes = [models.Index(fields=["floor_plan", "valid_to"], name="assets_position_plan")]

    def __str__(self) -> str:
        return f"{self.asset} @ {self.floor_plan}"
