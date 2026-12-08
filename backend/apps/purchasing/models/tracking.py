"""Journal de suivi des commandes (conception § 14.3, lot 10.1)."""

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class FollowUpEvent(models.TextChoices):
    SENT = "SENT", _("Envoi")
    CONFIRMATION_REQUESTED = "CONFIRMATION_REQUESTED", _("Demande de confirmation")
    CONFIRMED = "CONFIRMED", _("Accusé de réception")
    REMINDER = "REMINDER", _("Relance")
    DATE_CHANGED = "DATE_CHANGED", _("Report")
    SHIPPED = "SHIPPED", _("Expédition")
    CUSTOMS_UPDATE = "CUSTOMS_UPDATE", _("Douane")
    DELIVERED = "DELIVERED", _("Réception")
    ESCALATED = "ESCALATED", _("Escalade")
    NOTE = "NOTE", _("Note")


class FollowUpChannel(models.TextChoices):
    EMAIL = "EMAIL", _("E-mail")
    PHONE = "PHONE", _("Téléphone")
    VISIT = "VISIT", _("Visite")
    OTHER = "OTHER", _("Autre")


class OrderFollowUp(BaseModel):
    """Événement du suivi d'un BC, pour toute la commande ou une ligne."""

    purchase_order = models.ForeignKey(
        "purchasing.PurchaseOrder",
        verbose_name=_("BC"),
        on_delete=models.CASCADE,
        related_name="follow_ups",
    )
    line = models.ForeignKey(
        "purchasing.PurchaseOrderLine",
        verbose_name=_("ligne"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="follow_ups",
    )
    event_type = models.CharField(_("événement"), max_length=25, choices=FollowUpEvent.choices)
    channel = models.CharField(
        _("canal"), max_length=10, choices=FollowUpChannel.choices, blank=True
    )
    is_automatic = models.BooleanField(_("automatique"), default=False)
    contact = models.ForeignKey(
        "core.CompanyContact",
        verbose_name=_("contact"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    old_date = models.DateField(_("ancienne date"), null=True, blank=True)
    new_date = models.DateField(_("nouvelle date"), null=True, blank=True)
    comment = models.TextField(_("commentaire"), blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("auteur"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    occurred_at = models.DateTimeField(_("le"), default=timezone.now, db_index=True)

    class Meta:
        verbose_name = _("événement de suivi")
        verbose_name_plural = _("journal de suivi")
        ordering = ["-occurred_at", "-created_at"]

    def __str__(self) -> str:
        return f"{self.event_type} {self.occurred_at:%Y-%m-%d}"


QTY = {"max_digits": 14, "decimal_places": 3}


class TransportMode(models.TextChoices):
    ROAD = "ROAD", _("Route")
    SEA = "SEA", _("Maritime")
    AIR = "AIR", _("Aérien")
    EXPRESS = "EXPRESS", _("Express")
    SUPPLIER_DELIVERY = "SUPPLIER_DELIVERY", _("Livraison du fournisseur")


class CustomsStatus(models.TextChoices):
    NOT_REQUIRED = "NOT_REQUIRED", _("Sans douane")
    PENDING = "PENDING", _("En attente")
    CLEARED = "CLEARED", _("Dédouanée")
    HELD = "HELD", _("Bloquée")


class ShipmentStatus(models.TextChoices):
    ANNOUNCED = "ANNOUNCED", _("Annoncée")
    IN_TRANSIT = "IN_TRANSIT", _("En transit")
    AT_CUSTOMS = "AT_CUSTOMS", _("En douane")
    DELIVERED = "DELIVERED", _("Livrée")
    CANCELLED = "CANCELLED", _("Annulée")


ACTIVE_SHIPMENT_STATES = (
    ShipmentStatus.ANNOUNCED,
    ShipmentStatus.IN_TRANSIT,
    ShipmentStatus.AT_CUSTOMS,
)


class Shipment(BaseModel):
    """Envoi annoncé par le fournisseur (expédition simple : transporteur en texte, E38)."""

    purchase_order = models.ForeignKey(
        "purchasing.PurchaseOrder",
        verbose_name=_("BC"),
        on_delete=models.CASCADE,
        related_name="shipments",
    )
    supplier_shipment_ref = models.CharField(_("n° d'expédition"), max_length=60, blank=True)
    shipped_on = models.DateField(_("expédiée le"), null=True, blank=True)
    transport_mode = models.CharField(
        _("transport"), max_length=20, choices=TransportMode.choices, default=TransportMode.ROAD
    )
    carrier_name = models.CharField(_("transporteur"), max_length=120, blank=True)
    tracking_number = models.CharField(_("n° de suivi"), max_length=80, blank=True)
    tracking_url = models.URLField(_("lien de suivi"), max_length=500, blank=True)
    forwarder_name = models.CharField(_("transitaire"), max_length=120, blank=True)
    customs_status = models.CharField(
        _("douane"),
        max_length=15,
        choices=CustomsStatus.choices,
        default=CustomsStatus.NOT_REQUIRED,
    )
    customs_ref = models.CharField(_("n° de déclaration"), max_length=60, blank=True)
    eta = models.DateField(_("arrivée prévue"), null=True, blank=True)
    arrived_on = models.DateField(_("arrivée le"), null=True, blank=True)
    status = models.CharField(
        _("statut"),
        max_length=15,
        choices=ShipmentStatus.choices,
        default=ShipmentStatus.ANNOUNCED,
    )

    class Meta:
        verbose_name = _("expédition")
        verbose_name_plural = _("expéditions")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.supplier_shipment_ref or self.tracking_number or str(self.pk)


class ShipmentLine(BaseModel):
    shipment = models.ForeignKey(
        Shipment, verbose_name=_("expédition"), on_delete=models.CASCADE, related_name="lines"
    )
    purchase_order_line = models.ForeignKey(
        "purchasing.PurchaseOrderLine",
        verbose_name=_("ligne de BC"),
        on_delete=models.CASCADE,
        related_name="shipment_lines",
    )
    quantity = models.DecimalField(_("quantité"), **QTY)

    class Meta:
        verbose_name = _("ligne d'expédition")
        verbose_name_plural = _("lignes d'expédition")
        ordering = ["created_at"]
