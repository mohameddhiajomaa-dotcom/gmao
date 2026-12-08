from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .assets import Asset, Criticality

# Critères de SPEC 2.1, dans cet ordre ; chacun est noté de 1 à 4.
CRITERIA: tuple[tuple[str, str], ...] = (
    ("safety", _("Sécurité")),
    ("production", _("Production")),
    ("quality", _("Qualité")),
    ("environment", _("Environnement")),
    ("cost", _("Coût")),
)
CRITERION_CODES = tuple(code for code, _label in CRITERIA)
DEFAULT_WEIGHTS = {"safety": 3, "production": 3, "quality": 2, "environment": 1, "cost": 1}
DEFAULT_THRESHOLD_A = Decimal("3.00")
DEFAULT_THRESHOLD_B = Decimal("2.00")


def _default_weights() -> dict:
    return dict(DEFAULT_WEIGHTS)


class CriticalityGrid(BaseModel):
    """Grille pondérée de l'organisation : note = Σ(poids × note) / Σ(poids)."""

    organisation = models.OneToOneField(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="criticality_grid",
    )
    weights = models.JSONField(_("poids"), default=_default_weights)
    threshold_a = models.DecimalField(
        _("seuil A"), max_digits=4, decimal_places=2, default=DEFAULT_THRESHOLD_A
    )
    threshold_b = models.DecimalField(
        _("seuil B"), max_digits=4, decimal_places=2, default=DEFAULT_THRESHOLD_B
    )

    class Meta:
        verbose_name = _("grille de criticité")
        verbose_name_plural = _("grilles de criticité")
        default_permissions = ("view", "change")

    def __str__(self) -> str:
        return str(self._meta.verbose_name)


class CriticalityAssessment(BaseModel):
    """Évaluation de la criticité d'une machine ou d'un composant ; immuable."""

    asset = models.ForeignKey(
        Asset,
        verbose_name=_("actif"),
        on_delete=models.CASCADE,
        related_name="criticality_assessments",
    )
    grid = models.ForeignKey(
        CriticalityGrid, verbose_name=_("grille"), on_delete=models.PROTECT, related_name="+"
    )
    scores = models.JSONField(_("notes"))
    weighted_score = models.DecimalField(_("note pondérée"), max_digits=4, decimal_places=2)
    result = models.CharField(_("criticité"), max_length=1, choices=Criticality.choices)
    assessed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("évaluée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    assessed_at = models.DateTimeField(_("évaluée le"), default=timezone.now)
    comment = models.TextField(_("commentaire"), blank=True)

    class Meta:
        verbose_name = _("évaluation de criticité")
        verbose_name_plural = _("évaluations de criticité")
        ordering = ["-assessed_at"]
        default_permissions = ()  # droits de la machine

    def __str__(self) -> str:
        return f"{self.asset} : {self.result}"
