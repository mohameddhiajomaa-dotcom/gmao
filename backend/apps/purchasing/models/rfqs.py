"""Demandes de prix et offres (SPEC 11.5, lot 21, E76).

Une demande de prix concerne un site ; ses lignes viennent de lignes de DA approuvées (regroupées
par article) ou directement d'articles du catalogue. Chaque fournisseur consulté reçoit son PDF ;
l'acheteur saisit son offre ; chaque ligne est attribuée à une offre au plus."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

QTY = {"max_digits": 14, "decimal_places": 3}
MONEY = {"max_digits": 16, "decimal_places": 3}
PRICE = {"max_digits": 16, "decimal_places": 4}


class RfqStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    SENT = "SENT", _("Envoyée")
    CLOSED = "CLOSED", _("Close")
    CANCELLED = "CANCELLED", _("Annulée")


# Une ligne de DA n'est que dans une demande de prix ouverte à la fois.
OPEN_RFQ_STATES = (RfqStatus.DRAFT, RfqStatus.SENT)


class Rfq(BaseModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="rfqs",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="rfqs"
    )
    code = models.CharField(_("code"), max_length=30)
    status = models.CharField(
        _("statut"), max_length=10, choices=RfqStatus.choices, default=RfqStatus.DRAFT
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("acheteur"),
        on_delete=models.PROTECT,
        related_name="rfqs",
    )
    response_due_on = models.DateField(_("réponse attendue le"), null=True, blank=True)
    sent_at = models.DateTimeField(_("envoyée le"), null=True, blank=True)
    closed_at = models.DateTimeField(_("close le"), null=True, blank=True)
    notes = models.TextField(_("notes"), blank=True)
    cancel_reason = models.TextField(_("motif d'annulation"), blank=True)

    class Meta:
        verbose_name = _("demande de prix")
        verbose_name_plural = _("demandes de prix")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["organisation", "code"], name="purchasing_rfq_code_uniq"
            )
        ]

    def __str__(self) -> str:
        return self.code


class RfqLine(BaseModel):
    rfq = models.ForeignKey(
        Rfq, verbose_name=_("demande de prix"), on_delete=models.CASCADE, related_name="lines"
    )
    position = models.PositiveSmallIntegerField(_("rang"), default=1)
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="rfq_lines",
    )
    description = models.CharField(_("désignation"), max_length=250, blank=True)
    quantity = models.DecimalField(_("quantité"), **QTY)
    unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    needed_by = models.DateField(_("souhaitée le"), null=True, blank=True)
    request_lines = models.ManyToManyField(
        "purchasing.PurchaseRequestLine",
        verbose_name=_("lignes de DA"),
        blank=True,
        related_name="rfq_lines",
    )

    class Meta:
        verbose_name = _("ligne de demande de prix")
        verbose_name_plural = _("lignes de demande de prix")
        ordering = ["position", "created_at"]


class InvitationStatus(models.TextChoices):
    INVITED = "INVITED", _("Invité")
    RESPONDED = "RESPONDED", _("A répondu")
    DECLINED = "DECLINED", _("A décliné")


class RfqSupplier(BaseModel):
    """Fournisseur consulté par une demande de prix."""

    rfq = models.ForeignKey(
        Rfq, verbose_name=_("demande de prix"), on_delete=models.CASCADE, related_name="suppliers"
    )
    supplier = models.ForeignKey(
        "core.Company",
        verbose_name=_("fournisseur"),
        on_delete=models.PROTECT,
        related_name="rfq_invitations",
    )
    contact = models.ForeignKey(
        "core.CompanyContact",
        verbose_name=_("contact"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    status = models.CharField(
        _("statut"),
        max_length=10,
        choices=InvitationStatus.choices,
        default=InvitationStatus.INVITED,
    )
    sent_at = models.DateTimeField(_("envoyée le"), null=True, blank=True)
    last_sent_at = models.DateTimeField(_("dernier envoi"), null=True, blank=True)
    reminder_count = models.PositiveSmallIntegerField(_("relances"), default=0)
    decline_reason = models.TextField(_("motif du déclin"), blank=True)

    class Meta:
        verbose_name = _("fournisseur consulté")
        verbose_name_plural = _("fournisseurs consultés")
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["rfq", "supplier"], name="purchasing_rfq_supplier_uniq")
        ]


class QuoteStatus(models.TextChoices):
    RECEIVED = "RECEIVED", _("Reçue")
    SELECTED = "SELECTED", _("Retenue")
    REJECTED = "REJECTED", _("Non retenue")


class Quote(BaseModel):
    """Offre d'un fournisseur consulté, saisie par l'acheteur (une par fournisseur)."""

    rfq = models.ForeignKey(
        Rfq, verbose_name=_("demande de prix"), on_delete=models.CASCADE, related_name="quotes"
    )
    rfq_supplier = models.OneToOneField(
        RfqSupplier,
        verbose_name=_("fournisseur consulté"),
        on_delete=models.CASCADE,
        related_name="quote",
    )
    reference = models.CharField(_("référence de l'offre"), max_length=60, blank=True)
    received_on = models.DateField(_("reçue le"), null=True, blank=True)
    valid_until = models.DateField(_("valable jusqu'au"), null=True, blank=True)
    currency = models.CharField(_("devise"), max_length=3)
    exchange_rate = models.DecimalField(
        _("taux de change"), max_digits=16, decimal_places=6, null=True, blank=True
    )
    incoterm = models.CharField(_("incoterm"), max_length=3, blank=True)
    payment_terms = models.CharField(_("conditions de paiement"), max_length=100, blank=True)
    shipping_fee = models.DecimalField(_("frais de port"), default=0, **MONEY)
    lead_time_days = models.PositiveIntegerField(_("délai (jours)"), null=True, blank=True)
    status = models.CharField(
        _("statut"), max_length=10, choices=QuoteStatus.choices, default=QuoteStatus.RECEIVED
    )
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("offre")
        verbose_name_plural = _("offres")
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"{self.rfq_id} · {self.rfq_supplier_id}"

    @property
    def supplier(self):
        return self.rfq_supplier.supplier


class QuoteLine(BaseModel):
    quote = models.ForeignKey(
        Quote, verbose_name=_("offre"), on_delete=models.CASCADE, related_name="lines"
    )
    rfq_line = models.ForeignKey(
        RfqLine,
        verbose_name=_("ligne de demande"),
        on_delete=models.CASCADE,
        related_name="quote_lines",
    )
    offered_item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("équivalent proposé"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    quantity = models.DecimalField(_("quantité proposée"), null=True, blank=True, **QTY)
    unit_price = models.DecimalField(_("prix unitaire"), **PRICE)
    lead_time_days = models.PositiveIntegerField(_("délai (jours)"), null=True, blank=True)
    comment = models.TextField(_("commentaire"), blank=True)
    awarded = models.BooleanField(_("retenue"), default=False)

    class Meta:
        verbose_name = _("ligne d'offre")
        verbose_name_plural = _("lignes d'offre")
        ordering = ["rfq_line__position", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["quote", "rfq_line"], name="purchasing_quote_line_uniq"
            ),
            models.UniqueConstraint(
                fields=["rfq_line"],
                condition=Q(awarded=True),
                name="purchasing_rfq_line_one_award",
            ),
        ]
