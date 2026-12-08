from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

from .organisation import Organisation, Site


class LookupValue(BaseModel, SoftDeleteModel):
    """Valeur d'une liste paramétrable (types d'OT, priorités, EPI…), voir `lookup_domains`."""

    organisation = models.ForeignKey(
        Organisation,
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="lookup_values",
    )
    domain = models.CharField(_("liste"), max_length=40)
    code = models.CharField(_("code"), max_length=30)
    label_fr = models.CharField(_("libellé (français)"), max_length=100)
    label_en = models.CharField(_("libellé (anglais)"), max_length=100, blank=True)
    system_category = models.CharField(_("catégorie système"), max_length=30, blank=True)
    rank = models.PositiveSmallIntegerField(_("rang"), default=0)
    color = models.CharField(_("couleur"), max_length=7, blank=True)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("valeur de liste")
        verbose_name_plural = _("listes de valeurs")
        ordering = ["domain", "rank", "label_fr"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "domain", "code"],
                condition=Q(deleted_at__isnull=True),
                name="core_lookup_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.domain} · {self.code} — {self.label_fr}"


class QuantityKind(models.TextChoices):
    COUNT = "COUNT", _("Dénombrement")
    MASS = "MASS", _("Masse")
    VOLUME = "VOLUME", _("Volume")
    LENGTH = "LENGTH", _("Longueur")
    TIME = "TIME", _("Durée")
    PRESSURE = "PRESSURE", _("Pression")
    TEMPERATURE = "TEMPERATURE", _("Température")
    OTHER = "OTHER", _("Autre")


class UnitOfMeasure(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        Organisation, verbose_name=_("organisation"), on_delete=models.PROTECT, related_name="units"
    )
    code = models.CharField(_("code"), max_length=20)
    label = models.CharField(_("libellé"), max_length=100)
    quantity_kind = models.CharField(
        _("nature"), max_length=20, choices=QuantityKind.choices, default=QuantityKind.COUNT
    )

    class Meta:
        verbose_name = _("unité")
        verbose_name_plural = _("unités")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"],
                condition=Q(deleted_at__isnull=True),
                name="core_unit_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.label}"


class CostCenter(BaseModel, SoftDeleteModel):
    site = models.ForeignKey(
        Site, verbose_name=_("site"), on_delete=models.PROTECT, related_name="cost_centers"
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=200)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("centre de coût")
        verbose_name_plural = _("centres de coût")
        ordering = ["site__code", "code"]
        constraints = [
            models.UniqueConstraint(
                fields=["site", "code"],
                condition=Q(deleted_at__isnull=True),
                name="core_costcenter_code_uniq_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"
