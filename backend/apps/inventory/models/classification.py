"""Classification multicritère des articles (lot 11.1) : pondération AHP des critères."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class ItemScoring(BaseModel):
    """Comparaisons par paires des critères de classification, poids et ratio de cohérence."""

    organisation = models.OneToOneField(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="item_scoring",
    )
    comparisons = models.JSONField(_("comparaisons par paires"), default=dict, blank=True)
    weights = models.JSONField(_("poids"), default=dict, blank=True)
    consistency_ratio = models.DecimalField(
        _("ratio de cohérence"), max_digits=6, decimal_places=4, default=0
    )

    class Meta:
        verbose_name = _("pondération de la classification des articles")
        verbose_name_plural = _("pondérations de la classification des articles")

    def __str__(self) -> str:
        return str(self.organisation_id)


class Importance(models.TextChoices):
    A = "A", _("Classe A")
    B = "B", _("Classe B")
    C = "C", _("Classe C")


class DemandRegularity(models.TextChoices):
    X = "X", _("Régulière")
    Y = "Y", _("Variable")
    Z = "Z", _("Erratique")


class MovementFrequency(models.TextChoices):
    F = "F", _("Rapide")
    S = "S", _("Lente")
    N = "N", _("Sans mouvement")


class ItemClassification(BaseModel):
    """Dernier classement calculé d'un article (12 mois glissants) : valeurs des critères, notes,
    classe d'importance, régularité (XYZ), fréquence (FSN), segment et propositions."""

    item = models.OneToOneField(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.CASCADE,
        related_name="classification",
    )
    values = models.JSONField(_("valeurs des critères"), default=dict, blank=True)
    scores = models.JSONField(_("notes des critères"), default=dict, blank=True)
    score = models.DecimalField(_("note"), max_digits=6, decimal_places=4, default=0)
    importance = models.CharField(
        _("classe d'importance"), max_length=1, choices=Importance.choices
    )
    xyz = models.CharField(_("régularité"), max_length=1, choices=DemandRegularity.choices)
    fsn = models.CharField(_("fréquence"), max_length=1, choices=MovementFrequency.choices)
    segment = models.CharField(_("segment"), max_length=8, db_index=True)
    proposed_policy = models.CharField(_("politique proposée"), max_length=20, blank=True)
    proposed_count_days = models.PositiveSmallIntegerField(
        _("fréquence de comptage proposée (jours)"), null=True, blank=True
    )
    reason = models.TextField(_("raison"), blank=True)
    computed_at = models.DateTimeField(_("calculé le"))

    class Meta:
        verbose_name = _("classification d'un article")
        verbose_name_plural = _("classifications des articles")

    def __str__(self) -> str:
        return f"{self.item_id} {self.segment}"
