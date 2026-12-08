"""Bons de commande (SPEC 11.6, lot 9 ; suivi et réceptions au lot 10)."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

QTY = {"max_digits": 14, "decimal_places": 3}
MONEY = {"max_digits": 16, "decimal_places": 3}
PRICE = {"max_digits": 16, "decimal_places": 4}


class PurchaseOrderStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    SENT = "SENT", _("Envoyé")
    CONFIRMED = "CONFIRMED", _("Confirmé")
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", _("Reçu en partie")
    RECEIVED = "RECEIVED", _("Reçu")
    CLOSED = "CLOSED", _("Clôturé")
    CANCELLED = "CANCELLED", _("Annulé")


class LineTracking(models.TextChoices):
    """Statut de suivi d'une ligne de BC (conception § 14.3), recalculé à chaque événement."""

    AWAITING_CONFIRMATION = "AWAITING_CONFIRMATION", _("En attente de confirmation")
    CONFIRMED = "CONFIRMED", _("Confirmée")
    SHIPPED = "SHIPPED", _("Expédiée")
    AT_CUSTOMS = "AT_CUSTOMS", _("En douane")
    PARTIALLY_RECEIVED = "PARTIALLY_RECEIVED", _("Reçue en partie")
    RECEIVED = "RECEIVED", _("Reçue")
    CANCELLED = "CANCELLED", _("Annulée")


OPEN_ORDER_STATES = (
    PurchaseOrderStatus.SENT,
    PurchaseOrderStatus.CONFIRMED,
    PurchaseOrderStatus.PARTIALLY_RECEIVED,
)


class PurchaseOrder(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="purchase_orders",
    )
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        related_name="purchase_orders",
    )
    code = models.CharField(_("code"), max_length=30)
    supplier = models.ForeignKey(
        "core.Company",
        verbose_name=_("fournisseur"),
        on_delete=models.PROTECT,
        related_name="purchase_orders",
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("acheteur"),
        on_delete=models.PROTECT,
        related_name="purchase_orders",
    )
    supplier_contact = models.ForeignKey(
        "core.CompanyContact",
        verbose_name=_("contact"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    status = models.CharField(
        _("statut"),
        max_length=20,
        choices=PurchaseOrderStatus.choices,
        default=PurchaseOrderStatus.DRAFT,
    )
    ordered_on = models.DateField(_("commandé le"), null=True, blank=True)
    sent_at = models.DateTimeField(_("envoyé le"), null=True, blank=True)
    supplier_order_ref = models.CharField(_("n° d'accusé de réception"), max_length=60, blank=True)
    confirmed_at = models.DateTimeField(_("confirmé le"), null=True, blank=True)
    requested_delivery_on = models.DateField(_("livraison souhaitée"), null=True, blank=True)
    currency = models.CharField(_("devise"), max_length=3)
    exchange_rate = models.DecimalField(
        _("taux de change"), max_digits=16, decimal_places=6, null=True, blank=True
    )
    incoterm = models.CharField(_("incoterm"), max_length=3, blank=True)
    shipping_fee = models.DecimalField(_("frais de port"), default=0, **MONEY)
    payment_terms = models.CharField(_("conditions de paiement"), max_length=100, blank=True)
    total_excl_tax = models.DecimalField(_("total HT"), default=0, **MONEY)
    total_tax = models.DecimalField(_("TVA"), default=0, **MONEY)
    notes = models.TextField(_("notes"), blank=True)
    cancel_reason = models.TextField(_("motif d'annulation"), blank=True)
    quote = models.ForeignKey(
        "purchasing.Quote",
        verbose_name=_("offre retenue"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_orders",
    )

    class Meta:
        verbose_name = _("bon de commande")
        verbose_name_plural = _("bons de commande")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.code

    @property
    def total_incl_tax(self) -> Decimal:
        return self.total_excl_tax + self.total_tax


class PurchaseOrderLine(BaseModel):
    purchase_order = models.ForeignKey(
        PurchaseOrder, verbose_name=_("BC"), on_delete=models.CASCADE, related_name="lines"
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_order_lines",
    )
    supplier_item = models.ForeignKey(
        "purchasing.SupplierItem",
        verbose_name=_("condition d'achat"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="order_lines",
    )
    description = models.CharField(_("désignation"), max_length=250, blank=True)
    quantity_ordered = models.DecimalField(_("quantité commandée"), **QTY)
    quantity_received = models.DecimalField(_("quantité reçue"), default=0, **QTY)
    unit_price = models.DecimalField(_("prix unitaire"), **PRICE)
    vat_rate = models.DecimalField(_("TVA (%)"), max_digits=5, decimal_places=2, default=19)
    warehouse = models.ForeignKey(
        "inventory.Warehouse",
        verbose_name=_("magasin"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_order_lines",
    )
    requested_on = models.DateField(_("date souhaitée"), null=True, blank=True)
    initial_promised_on = models.DateField(_("première date promise"), null=True, blank=True)
    promised_on = models.DateField(_("date promise"), null=True, blank=True)
    expected_on = models.DateField(_("arrivée prévue"), null=True, blank=True)
    reschedule_count = models.PositiveSmallIntegerField(_("reports"), default=0)
    tracking_status = models.CharField(
        _("suivi"), max_length=25, choices=LineTracking.choices, blank=True, default=""
    )
    reminder_count = models.PositiveSmallIntegerField(_("relances sans réponse"), default=0)
    last_reminder_at = models.DateTimeField(_("dernière relance"), null=True, blank=True)

    class Meta:
        verbose_name = _("ligne de BC")
        verbose_name_plural = _("lignes de BC")
        ordering = ["created_at"]

    @property
    def amount(self) -> Decimal:
        return (self.quantity_ordered * self.unit_price).quantize(Decimal("0.001"))

    @property
    def remaining(self) -> Decimal:
        return max(self.quantity_ordered - self.quantity_received, Decimal(0))
