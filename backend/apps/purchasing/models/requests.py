"""Demandes d'achat et approbation par niveaux (SPEC 11.4, Q6, lot 9)."""

from decimal import Decimal

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel

QTY = {"max_digits": 14, "decimal_places": 3}
MONEY = {"max_digits": 16, "decimal_places": 3}


class RequestOrigin(models.TextChoices):
    MANUAL = "MANUAL", _("Manuelle")
    WORK_ORDER = "WORK_ORDER", _("Depuis un OT")
    REORDER = "REORDER", _("Point de commande")
    SAFETY_STOCK = "SAFETY_STOCK", _("Stock de sécurité")
    CALENDAR = "CALENDAR", _("Méthode calendaire")
    JUST_IN_TIME = "JUST_IN_TIME", _("Juste-à-temps")
    ON_DEMAND = "ON_DEMAND", _("À la demande")


# Origines des DA créées par le moteur de réapprovisionnement (lot 11.3) : toutes en brouillon.
AUTO_ORIGINS = (
    RequestOrigin.REORDER,
    RequestOrigin.CALENDAR,
    RequestOrigin.JUST_IN_TIME,
    RequestOrigin.ON_DEMAND,
    RequestOrigin.SAFETY_STOCK,
)


class RequestPriority(models.TextChoices):
    NORMAL = "NORMAL", _("Normale")
    URGENT = "URGENT", _("Urgente")


class PurchaseRequestStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    SUBMITTED = "SUBMITTED", _("Soumise")
    APPROVED = "APPROVED", _("Approuvée")
    REJECTED = "REJECTED", _("Rejetée")
    ORDERED = "ORDERED", _("Commandée")
    CANCELLED = "CANCELLED", _("Annulée")


class PurchaseRequest(BaseModel, SoftDeleteModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="purchase_requests",
    )
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        related_name="purchase_requests",
    )
    code = models.CharField(_("code"), max_length=30)
    origin = models.CharField(
        _("origine"), max_length=20, choices=RequestOrigin.choices, default=RequestOrigin.MANUAL
    )
    priority = models.CharField(
        _("priorité"),
        max_length=10,
        choices=RequestPriority.choices,
        default=RequestPriority.NORMAL,
    )
    status = models.CharField(
        _("statut"),
        max_length=12,
        choices=PurchaseRequestStatus.choices,
        default=PurchaseRequestStatus.DRAFT,
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("demandeur"),
        on_delete=models.PROTECT,
        related_name="purchase_requests",
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_requests",
    )
    preferred_supplier = models.ForeignKey(
        "core.Company",
        verbose_name=_("fournisseur souhaité"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    needed_by = models.DateField(_("besoin le"), null=True, blank=True)
    estimated_total = models.DecimalField(_("montant estimé (TND)"), default=0, **MONEY)
    current_level = models.PositiveSmallIntegerField(_("niveau en attente"), default=0)
    justification = models.TextField(_("justification"), blank=True)

    class Meta:
        verbose_name = _("demande d'achat")
        verbose_name_plural = _("demandes d'achat")
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.code


class PurchaseRequestLine(BaseModel):
    purchase_request = models.ForeignKey(
        PurchaseRequest, verbose_name=_("DA"), on_delete=models.CASCADE, related_name="lines"
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="purchase_request_lines",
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
    estimated_unit_price = models.DecimalField(
        _("prix unitaire estimé (TND)"), null=True, blank=True, **MONEY
    )
    warehouse = models.ForeignKey(
        "inventory.Warehouse",
        verbose_name=_("magasin de destination"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    work_order_part = models.ForeignKey(
        "work.WorkOrderPart",
        verbose_name=_("pièce d'OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="purchase_request_lines",
    )
    purchase_order_line = models.ForeignKey(
        "purchasing.PurchaseOrderLine",
        verbose_name=_("ligne de BC"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="request_lines",
    )

    class Meta:
        verbose_name = _("ligne de DA")
        verbose_name_plural = _("lignes de DA")
        ordering = ["created_at"]

    @property
    def amount(self) -> Decimal:
        if self.estimated_unit_price is None:
            return Decimal(0)
        return (self.quantity * self.estimated_unit_price).quantize(Decimal("0.001"))


class ApprovalRule(BaseModel):
    """Niveau d'approbation : il s'applique quand le montant de la DA dépasse `min_amount`."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.CASCADE,
        related_name="approval_rules",
    )
    level = models.PositiveSmallIntegerField(_("niveau"))
    min_amount = models.DecimalField(_("au-delà de (TND)"), default=0, **MONEY)
    role = models.ForeignKey(
        "core.Role", verbose_name=_("rôle approbateur"), on_delete=models.PROTECT, related_name="+"
    )

    class Meta:
        verbose_name = _("règle d'approbation")
        verbose_name_plural = _("règles d'approbation")
        ordering = ["organisation", "level"]
        constraints = [
            models.UniqueConstraint(fields=["organisation", "level"], name="uniq_approval_level")
        ]


class ApprovalDecision(models.TextChoices):
    APPROVED = "APPROVED", _("Approuvée")
    REJECTED = "REJECTED", _("Rejetée")


class PurchaseApproval(BaseModel):
    purchase_request = models.ForeignKey(
        PurchaseRequest, verbose_name=_("DA"), on_delete=models.CASCADE, related_name="approvals"
    )
    level = models.PositiveSmallIntegerField(_("niveau"))
    rule = models.ForeignKey(
        ApprovalRule,
        verbose_name=_("règle"),
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )
    approver = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("approbateur"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    decision = models.CharField(_("décision"), max_length=10, choices=ApprovalDecision.choices)
    decided_at = models.DateTimeField(_("le"))
    comment = models.TextField(_("commentaire"), blank=True)

    class Meta:
        verbose_name = _("approbation")
        verbose_name_plural = _("approbations")
        ordering = ["decided_at"]
