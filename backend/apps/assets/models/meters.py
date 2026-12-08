"""Compteurs et relevés (lot 15, SPEC 2.4) : heures de marche, cycles, distance… Les relevés sont
immuables (une erreur se corrige par un nouveau relevé) ; ils alimentent l'usage des composants
(D17, règle 19) et, au lot 16, les plans préventifs sur compteur."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class MeterType(models.TextChoices):
    RUNNING_HOURS = "RUNNING_HOURS", _("Heures de marche")
    CYCLES = "CYCLES", _("Cycles")
    DISTANCE = "DISTANCE", _("Distance")
    OTHER = "OTHER", _("Autre")


class ReadingSource(models.TextChoices):
    MANUAL = "MANUAL", _("Saisie")
    IMPORT = "IMPORT", _("Import")
    WORK_ORDER = "WORK_ORDER", _("OT")


class Meter(BaseModel, SoftDeleteModel):
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine ou composant"),
        on_delete=models.PROTECT,
        related_name="meters",
    )
    code = models.CharField(_("code"), max_length=20)
    name = models.CharField(_("nom"), max_length=150)
    meter_type = models.CharField(_("type"), max_length=15, choices=MeterType.choices)
    unit = models.CharField(_("unité"), max_length=20, blank=True)
    current_value = models.DecimalField(
        _("valeur actuelle"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    last_reading_at = models.DateTimeField(_("dernier relevé"), null=True, blank=True)
    avg_daily_usage = models.DecimalField(
        _("moyenne par jour"), max_digits=12, decimal_places=1, null=True, blank=True
    )

    class Meta:
        verbose_name = _("compteur")
        verbose_name_plural = _("compteurs")
        ordering = ["code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "asset",
                condition=Q(deleted_at__isnull=True),
                name="assets_meter_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.asset_id} · {self.code}"


class MeterReading(models.Model):
    """Relevé daté d'un compteur : valeur cumulée, delta depuis le relevé précédent."""

    id = models.BigAutoField(primary_key=True)
    meter = models.ForeignKey(
        Meter, verbose_name=_("compteur"), on_delete=models.CASCADE, related_name="readings"
    )
    value = models.DecimalField(_("valeur"), max_digits=14, decimal_places=1)
    delta = models.DecimalField(_("écart"), max_digits=14, decimal_places=1)
    read_at = models.DateTimeField(_("relevé le"))
    is_reset = models.BooleanField(_("remise à zéro"), default=False)
    source = models.CharField(
        _("source"), max_length=12, choices=ReadingSource.choices, default=ReadingSource.MANUAL
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="meter_readings",
    )
    created_at = models.DateTimeField(_("créé le"), auto_now_add=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("saisi par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("relevé de compteur")
        verbose_name_plural = _("relevés de compteur")
        ordering = ["-read_at", "-id"]
        indexes = [models.Index(fields=["meter", "-read_at"], name="assets_reading_meter_idx")]

    def __str__(self) -> str:
        return f"{self.meter_id} · {self.value}"
