"""Inventaires (SPEC 10.6, lot 11.2, E41) : tournant, annuel ou à la demande ; comptage à
l'aveugle et à chaud, écarts validés par le responsable puis ajustés au CUMP."""

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .stock import MONEY, QTY, ItemStock, Lot, StockMovement, Warehouse


class CountMode(models.TextChoices):
    CYCLE = "CYCLE", _("Tournant")
    ANNUAL = "ANNUAL", _("Annuel")
    ON_DEMAND = "ON_DEMAND", _("À la demande")


class CountStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    IN_PROGRESS = "IN_PROGRESS", _("En cours")
    COUNTED = "COUNTED", _("Compté")
    VALIDATED = "VALIDATED", _("Validé")
    CANCELLED = "CANCELLED", _("Annulé")


OPEN_STATUSES = (CountStatus.DRAFT, CountStatus.IN_PROGRESS, CountStatus.COUNTED)


class StockCount(BaseModel):
    """Inventaire d'un magasin ; ses lignes sont fixées à la création."""

    warehouse = models.ForeignKey(
        Warehouse, verbose_name=_("magasin"), on_delete=models.PROTECT, related_name="counts"
    )
    code = models.CharField(_("code"), max_length=30, unique=True)
    mode = models.CharField(_("mode"), max_length=10, choices=CountMode.choices)
    status = models.CharField(
        _("statut"), max_length=12, choices=CountStatus.choices, default=CountStatus.DRAFT
    )
    planned_on = models.DateField(_("prévu le"), null=True, blank=True)
    selection = models.JSONField(_("sélection"), default=dict, blank=True)
    counted_at = models.DateTimeField(_("compté le"), null=True, blank=True)
    validated_by = models.ForeignKey(
        "core.User",
        verbose_name=_("validé par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    validated_at = models.DateTimeField(_("validé le"), null=True, blank=True)
    comment = models.TextField(_("commentaire"), blank=True)

    class Meta:
        verbose_name = _("inventaire")
        verbose_name_plural = _("inventaires")
        ordering = ["-created_at"]
        permissions = [("validate_stockcount", _("Valider les écarts d'inventaire"))]
        constraints = [
            # Un seul inventaire annuel ouvert par magasin.
            models.UniqueConstraint(
                fields=["warehouse"],
                condition=Q(mode="ANNUAL", status__in=["DRAFT", "IN_PROGRESS", "COUNTED"]),
                name="uniq_open_annual_count",
            )
        ]

    def __str__(self) -> str:
        return self.code

    @property
    def is_open(self) -> bool:
        return self.status in OPEN_STATUSES


class StockCountLine(BaseModel):
    """Ligne d'un inventaire : une ligne de stock (et un lot pour un article suivi par lot).
    La quantité attendue est figée à la saisie du comptage (inventaire à chaud)."""

    stock_count = models.ForeignKey(
        StockCount, verbose_name=_("inventaire"), on_delete=models.CASCADE, related_name="lines"
    )
    item_stock = models.ForeignKey(
        ItemStock,
        verbose_name=_("ligne de stock"),
        on_delete=models.PROTECT,
        related_name="count_lines",
    )
    lot = models.ForeignKey(
        Lot,
        verbose_name=_("lot"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="count_lines",
    )
    expected_qty = models.DecimalField(_("attendu"), null=True, blank=True, **QTY)
    counted_qty = models.DecimalField(_("compté"), null=True, blank=True, **QTY)
    # Lot 20.1 (E74) : article sérialisé, n° en stock à la saisie et n° comptés.
    expected_serials = models.JSONField(_("n° attendus"), null=True, blank=True)
    counted_serials = models.JSONField(_("n° comptés"), null=True, blank=True)
    variance = models.DecimalField(_("écart"), null=True, blank=True, **QTY)
    variance_value = models.DecimalField(_("valeur de l'écart"), null=True, blank=True, **MONEY)
    counted_by = models.ForeignKey(
        "core.User",
        verbose_name=_("compté par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    counted_at = models.DateTimeField(_("compté le"), null=True, blank=True)
    adjustment = models.ForeignKey(
        StockMovement,
        verbose_name=_("ajustement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="count_lines",
    )

    class Meta:
        verbose_name = _("ligne d'inventaire")
        verbose_name_plural = _("lignes d'inventaire")
        ordering = ["item_stock__default_bin__code", "item_stock__item__code", "lot__number"]
        constraints = [
            models.UniqueConstraint(
                fields=["stock_count", "item_stock", "lot"],
                nulls_distinct=False,
                name="uniq_count_line",
            )
        ]

    def __str__(self) -> str:
        return f"{self.stock_count_id} · {self.item_stock_id}"
