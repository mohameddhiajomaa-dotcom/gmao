from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class FailureLevel(models.TextChoices):
    CLASS = "CLASS", _("Classe")
    PROBLEM = "PROBLEM", _("Problème")
    CAUSE = "CAUSE", _("Cause")
    REMEDY = "REMEDY", _("Remède")


LEVEL_ORDER = [FailureLevel.CLASS, FailureLevel.PROBLEM, FailureLevel.CAUSE, FailureLevel.REMEDY]


class FailureCode(BaseModel, SoftDeleteModel):
    """Code de défaillance (SPEC 6) : Classe → Problème → Cause → Remède (ISO 14224)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="failure_codes",
    )
    parent = models.ForeignKey(
        "self",
        verbose_name=_("parent"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="children",
    )
    level = models.CharField(_("niveau"), max_length=10, choices=FailureLevel.choices)
    code = models.CharField(_("code"), max_length=30)
    label_fr = models.CharField(_("libellé (français)"), max_length=150)
    label_en = models.CharField(_("libellé (anglais)"), max_length=150, blank=True)
    asset_classes = models.ManyToManyField(
        "assets.AssetClass",
        verbose_name=_("familles concernées"),
        blank=True,
        related_name="failure_codes",
        help_text=_("Niveau Classe seulement ; vide : toutes les familles."),
    )
    is_active = models.BooleanField(_("actif"), default=True)
    # Bloc 1 : autres noms du même mode (« dégagement d'huile » → « Fuite d'huile »).
    synonyms = models.JSONField(_("synonymes"), default=list, blank=True)

    class Meta:
        verbose_name = _("code de défaillance")
        verbose_name_plural = _("codes de défaillance")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                "organisation",
                Upper("code"),
                condition=Q(deleted_at__isnull=True),
                name="work_failure_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.label_fr}"

    def label_for(self, language: str | None) -> str:
        if language and language.startswith("en") and self.label_en:
            return self.label_en
        return self.label_fr
