"""Conditions d'achat par article et par fournisseur, historique des prix (SPEC 11.2, lot 9)."""

from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

PRICE = {"max_digits": 16, "decimal_places": 4}
QTY = {"max_digits": 14, "decimal_places": 3}


class SupplierItem(BaseModel):
    """Ce qu'un fournisseur propose pour un article ; rang 1 = fournisseur principal."""

    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        related_name="supplier_items",
    )
    supplier = models.ForeignKey(
        "core.Company",
        verbose_name=_("fournisseur"),
        on_delete=models.PROTECT,
        related_name="supplied_items",
    )
    supplier_reference = models.CharField(_("référence fournisseur"), max_length=60, blank=True)
    unit_price = models.DecimalField(_("prix unitaire"), **PRICE)
    currency = models.CharField(_("devise"), max_length=3, blank=True)
    purchase_unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité d'achat"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    pack_quantity = models.DecimalField(_("conditionnement"), default=1, **QTY)
    min_order_qty = models.DecimalField(_("quantité minimale"), default=0, **QTY)
    lead_time_days = models.PositiveIntegerField(_("délai (jours)"), null=True, blank=True)
    price_valid_until = models.DateField(_("prix valable jusqu'au"), null=True, blank=True)
    preference_rank = models.PositiveSmallIntegerField(_("rang de préférence"), default=1)
    is_active = models.BooleanField(_("active"), default=True)

    class Meta:
        verbose_name = _("condition d'achat")
        verbose_name_plural = _("conditions d'achat")
        ordering = ["item", "preference_rank", "supplier__name"]
        constraints = [
            models.UniqueConstraint(fields=["item", "supplier"], name="uniq_supplier_item"),
        ]

    def __str__(self) -> str:
        return f"{self.supplier_id} → {self.item_id}"

    @property
    def is_main(self) -> bool:
        return self.is_active and self.preference_rank == 1


class PriceSource(models.TextChoices):
    MANUAL = "MANUAL", _("Saisie")
    QUOTE = "QUOTE", _("Offre retenue")
    PURCHASE_ORDER = "PURCHASE_ORDER", _("Bon de commande")


class PriceHistory(BaseModel):
    """Une ligne à chaque changement de prix (saisie, offre retenue, BC envoyé)."""

    supplier_item = models.ForeignKey(
        SupplierItem, verbose_name=_("condition"), on_delete=models.CASCADE, related_name="prices"
    )
    unit_price = models.DecimalField(_("prix unitaire"), **PRICE)
    currency = models.CharField(_("devise"), max_length=3)
    effective_on = models.DateField(_("le"))
    source = models.CharField(_("origine"), max_length=20, choices=PriceSource.choices)
    source_object_id = models.UUIDField(_("objet d'origine"), null=True, blank=True)

    class Meta:
        verbose_name = _("prix historique")
        verbose_name_plural = _("historique des prix")
        ordering = ["effective_on", "created_at"]
