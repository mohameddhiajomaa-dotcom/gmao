"""Réceptions des commandes (SPEC 11.6, lot 10.1) : seule la quantité acceptée entre en stock."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

QTY = {"max_digits": 14, "decimal_places": 3}
UNIT_COST = {"max_digits": 16, "decimal_places": 4}


class Receipt(BaseModel):
    purchase_order = models.ForeignKey(
        "purchasing.PurchaseOrder",
        verbose_name=_("BC"),
        on_delete=models.PROTECT,
        related_name="receipts",
    )
    shipment = models.ForeignKey(
        "purchasing.Shipment",
        verbose_name=_("expédition"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="receipts",
    )
    code = models.CharField(_("code"), max_length=30)
    received_at = models.DateTimeField(_("reçue le"), db_index=True)
    received_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("reçue par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    delivery_note_ref = models.CharField(_("n° de bon de livraison"), max_length=60, blank=True)
    comment = models.TextField(_("commentaire"), blank=True)

    class Meta:
        verbose_name = _("réception")
        verbose_name_plural = _("réceptions")
        ordering = ["-received_at", "-created_at"]

    def __str__(self) -> str:
        return self.code


class ReceiptLine(BaseModel):
    receipt = models.ForeignKey(
        Receipt, verbose_name=_("réception"), on_delete=models.CASCADE, related_name="lines"
    )
    purchase_order_line = models.ForeignKey(
        "purchasing.PurchaseOrderLine",
        verbose_name=_("ligne de BC"),
        on_delete=models.PROTECT,
        related_name="receipt_lines",
    )
    quantity_received = models.DecimalField(_("quantité reçue"), **QTY)
    quantity_accepted = models.DecimalField(_("quantité acceptée"), **QTY)
    quantity_rejected = models.DecimalField(_("quantité refusée"), **QTY)
    unit_cost = models.DecimalField(_("coût unitaire (TND)"), **UNIT_COST)
    lot_number = models.CharField(_("n° de lot"), max_length=60, blank=True)
    expires_on = models.DateField(_("péremption"), null=True, blank=True)
    serial_numbers = models.JSONField(_("n° de série"), default=list, blank=True)
    stock_movement = models.OneToOneField(
        "inventory.StockMovement",
        verbose_name=_("mouvement de stock"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="receipt_line",
    )

    class Meta:
        verbose_name = _("ligne de réception")
        verbose_name_plural = _("lignes de réception")
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(quantity_received__gt=0)
                & Q(quantity_accepted__gte=0)
                & Q(quantity_accepted__lte=F("quantity_received"))
                & Q(quantity_rejected=F("quantity_received") - F("quantity_accepted")),
                name="receipt_line_quantities",
            )
        ]

    @property
    def value(self) -> Decimal:
        """Valeur acceptée en TND."""
        return (self.quantity_accepted * self.unit_cost).quantize(Decimal("0.001"))


class NonConformityType(models.TextChoices):
    QUANTITY = "QUANTITY", _("Quantité")
    QUALITY = "QUALITY", _("Qualité")
    WRONG_ITEM = "WRONG_ITEM", _("Mauvais article")
    DAMAGED = "DAMAGED", _("Endommagé")
    DOCUMENTATION = "DOCUMENTATION", _("Documents")


class NonConformityStatus(models.TextChoices):
    OPEN = "OPEN", _("Ouverte")
    CLAIMED = "CLAIMED", _("Réclamée")
    RETURNED = "RETURNED", _("Retournée")
    CLOSED = "CLOSED", _("Clôturée")


class Resolution(models.TextChoices):
    CREDIT_NOTE = "CREDIT_NOTE", _("Avoir")
    REPLACEMENT = "REPLACEMENT", _("Remplacement")
    ACCEPTED_WITH_DEROGATION = "ACCEPTED_WITH_DEROGATION", _("Acceptée par dérogation")


class NonConformity(BaseModel):
    """Non-conformité d'une réception (SPEC 11.6) : refus à la réception (jamais entré en stock)
    ou défaut constaté après coup (en stock, retour par mouvement `RETURN_TO_SUPPLIER`)."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="nonconformities",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    code = models.CharField(_("code"), max_length=30)
    receipt_line = models.ForeignKey(
        ReceiptLine,
        verbose_name=_("ligne de réception"),
        on_delete=models.PROTECT,
        related_name="nonconformities",
    )
    purchase_order = models.ForeignKey(
        "purchasing.PurchaseOrder",
        verbose_name=_("BC"),
        on_delete=models.PROTECT,
        related_name="nonconformities",
    )
    supplier = models.ForeignKey(
        "core.Company",
        verbose_name=_("fournisseur"),
        on_delete=models.PROTECT,
        related_name="nonconformities",
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    nc_type = models.CharField(_("type"), max_length=15, choices=NonConformityType.choices)
    quantity = models.DecimalField(_("quantité"), **QTY)
    description = models.TextField(_("description"))
    in_stock = models.BooleanField(_("constatée après l'entrée en stock"), default=False)
    status = models.CharField(
        _("statut"),
        max_length=10,
        choices=NonConformityStatus.choices,
        default=NonConformityStatus.OPEN,
    )
    claimed_at = models.DateTimeField(_("réclamée le"), null=True, blank=True)
    returned_at = models.DateTimeField(_("retournée le"), null=True, blank=True)
    return_ref = models.CharField(_("n° de retour"), max_length=60, blank=True)
    return_movement = models.ForeignKey(
        "inventory.StockMovement",
        verbose_name=_("mouvement de retour"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    derogation_movement = models.ForeignKey(
        "inventory.StockMovement",
        verbose_name=_("entrée par dérogation"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    resolution = models.CharField(
        _("résolution"), max_length=30, choices=Resolution.choices, blank=True
    )
    resolution_comment = models.TextField(_("commentaire de résolution"), blank=True)
    closed_at = models.DateTimeField(_("clôturée le"), null=True, blank=True)
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("clôturée par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("non-conformité")
        verbose_name_plural = _("non-conformités")
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="nc_quantity")]

    def __str__(self) -> str:
        return self.code
