from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .assets import Asset


class AssetMovement(BaseModel):
    """Déplacement d'une machine ou d'un composant (règle 6) ; immuable."""

    asset = models.ForeignKey(
        Asset, verbose_name=_("actif"), on_delete=models.CASCADE, related_name="movements"
    )
    from_location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("emplacement d'origine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    to_location = models.ForeignKey(
        "locations.Location",
        verbose_name=_("emplacement d'arrivée"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    from_parent = models.ForeignKey(
        Asset,
        verbose_name=_("parent d'origine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    to_parent = models.ForeignKey(
        Asset,
        verbose_name=_("parent d'arrivée"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    moved_at = models.DateTimeField(_("déplacé le"), default=timezone.now)
    moved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("déplacé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    reason = models.TextField(_("motif"), blank=True)

    class Meta:
        verbose_name = _("mouvement")
        verbose_name_plural = _("mouvements")
        ordering = ["-moved_at"]
        default_permissions = ()  # droits de la machine

    def __str__(self) -> str:
        return f"{self.asset} ({self.moved_at:%Y-%m-%d})"
