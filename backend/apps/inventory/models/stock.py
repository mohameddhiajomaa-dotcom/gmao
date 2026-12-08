"""Stock (SPEC 10.3 à 10.6, conception 02 § 13, lot 8) : magasins, emplacements de rangement,
soldes par magasin, lots, mouvements valorisés au CUMP, réservations et ruptures."""

from decimal import Decimal

from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class Warehouse(BaseModel, SoftDeleteModel):
    """Magasin d'un site ; un magasin principal par site sert les pièces des OT par défaut."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="warehouses"
    )
    code = models.CharField(_("code"), max_length=30)
    name = models.CharField(_("nom"), max_length=150)
    manager = models.ForeignKey(
        "people.Employee",
        verbose_name=_("responsable"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_warehouses",
    )
    is_default = models.BooleanField(_("magasin principal"), default=False)
    is_active = models.BooleanField(_("actif"), default=True)
    # Lot 19.1 (E72) : position du magasin sur un plan d'usine (mètres).
    floor_plan = models.ForeignKey(
        "locations.FloorPlan",
        verbose_name=_("plan d'usine"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="warehouses",
    )
    x_m = models.DecimalField(_("x (m)"), max_digits=9, decimal_places=3, null=True, blank=True)
    y_m = models.DecimalField(_("y (m)"), max_digits=9, decimal_places=3, null=True, blank=True)

    class Meta:
        verbose_name = _("magasin")
        verbose_name_plural = _("magasins")
        ordering = ["site__code", "code"]
        constraints = [
            models.UniqueConstraint(
                "site",
                Upper("code"),
                condition=Q(deleted_at__isnull=True),
                name="uniq_warehouse_code_alive",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"


class Bin(BaseModel):
    """Emplacement de rangement codifié allée-étagère-niveau-case (SPEC 10.3)."""

    warehouse = models.ForeignKey(
        Warehouse, verbose_name=_("magasin"), on_delete=models.PROTECT, related_name="bins"
    )
    aisle = models.CharField(_("allée"), max_length=10)
    rack = models.CharField(_("étagère"), max_length=10, blank=True)
    level = models.CharField(_("niveau"), max_length=10, blank=True)
    slot = models.CharField(_("case"), max_length=10, blank=True)
    code = models.CharField(_("code"), max_length=50)
    is_active = models.BooleanField(_("actif"), default=True)

    class Meta:
        verbose_name = _("emplacement de rangement")
        verbose_name_plural = _("emplacements de rangement")
        ordering = ["warehouse", "code"]
        constraints = [
            models.UniqueConstraint(fields=["warehouse", "code"], name="uniq_bin_code"),
        ]

    def __str__(self) -> str:
        return f"{self.warehouse.code} · {self.code}"


QTY = {"max_digits": 14, "decimal_places": 3}
MONEY = {"max_digits": 16, "decimal_places": 3}
UNIT_COST = {"max_digits": 16, "decimal_places": 4}


class Lot(BaseModel):
    """Lot de fabrication d'un article suivi par lot (SPEC 10.1), avec sa date de péremption."""

    item = models.ForeignKey(
        "inventory.Item", verbose_name=_("article"), on_delete=models.PROTECT, related_name="lots"
    )
    number = models.CharField(_("numéro de lot"), max_length=60)
    expires_on = models.DateField(_("péremption"), null=True, blank=True)
    received_on = models.DateField(_("première entrée"), null=True, blank=True)

    class Meta:
        verbose_name = _("lot")
        verbose_name_plural = _("lots")
        ordering = ["item", "expires_on", "number"]
        constraints = [models.UniqueConstraint(fields=["item", "number"], name="uniq_lot_number")]

    def __str__(self) -> str:
        return self.number

    def is_expired(self, on=None) -> bool:
        return self.expires_on is not None and self.expires_on < (on or timezone.localdate())


class ItemStock(BaseModel):
    """Solde d'un article dans un magasin. Seul `inventory.services.stock` l'écrit."""

    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        related_name="stock_lines",
    )
    warehouse = models.ForeignKey(
        Warehouse, verbose_name=_("magasin"), on_delete=models.PROTECT, related_name="stock_lines"
    )
    default_bin = models.ForeignKey(
        Bin,
        verbose_name=_("emplacement"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stock_lines",
    )
    qty_on_hand = models.DecimalField(_("physique"), default=0, **QTY)
    qty_reserved = models.DecimalField(_("réservé"), default=0, **QTY)
    qty_on_order = models.DecimalField(_("en commande"), default=0, **QTY)
    qty_in_repair = models.DecimalField(_("en réparation"), default=0, **QTY)
    average_cost = models.DecimalField(_("CUMP"), default=0, **UNIT_COST)
    last_movement_at = models.DateTimeField(_("dernier mouvement"), null=True, blank=True)
    last_issue_at = models.DateTimeField(_("dernière sortie"), null=True, blank=True)
    last_counted_on = models.DateField(_("dernier comptage"), null=True, blank=True)

    class Meta:
        verbose_name = _("ligne de stock")
        verbose_name_plural = _("lignes de stock")
        ordering = ["item__code", "warehouse__code"]
        constraints = [
            models.UniqueConstraint(fields=["item", "warehouse"], name="uniq_item_stock"),
            models.CheckConstraint(
                condition=Q(qty_on_hand__gte=0) & Q(qty_reserved__gte=0),
                name="item_stock_not_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} @ {self.warehouse_id}"

    @property
    def qty_available(self) -> Decimal:
        return self.qty_on_hand - self.qty_reserved

    @property
    def value(self) -> Decimal:
        return (self.qty_on_hand * self.average_cost).quantize(Decimal("0.001"))


class LotStock(BaseModel):
    lot = models.ForeignKey(
        Lot, verbose_name=_("lot"), on_delete=models.PROTECT, related_name="stock_lines"
    )
    item_stock = models.ForeignKey(
        ItemStock, verbose_name=_("ligne de stock"), on_delete=models.CASCADE, related_name="lots"
    )
    quantity = models.DecimalField(_("quantité"), default=0, **QTY)

    class Meta:
        verbose_name = _("stock d'un lot")
        verbose_name_plural = _("stocks des lots")
        constraints = [
            models.UniqueConstraint(fields=["lot", "item_stock"], name="uniq_lot_stock"),
            models.CheckConstraint(condition=Q(quantity__gte=0), name="lot_stock_not_negative"),
        ]


class MovementType(models.TextChoices):
    RECEIPT = "RECEIPT", _("Entrée")
    ISSUE = "ISSUE", _("Sortie")
    RETURN = "RETURN", _("Retour")
    TRANSFER_OUT = "TRANSFER_OUT", _("Transfert (départ)")
    TRANSFER_IN = "TRANSFER_IN", _("Transfert (arrivée)")
    ADJUSTMENT = "ADJUSTMENT", _("Ajustement")
    SCRAP = "SCRAP", _("Rebut")
    RETURN_TO_SUPPLIER = "RETURN_TO_SUPPLIER", _("Retour fournisseur")
    # Lot 20.2 (E75) : unité sérialisée envoyée en réparation depuis le stock, ou qui en revient.
    SENT_TO_REPAIR = "SENT_TO_REPAIR", _("Envoi en réparation")
    RETURN_FROM_REPAIR = "RETURN_FROM_REPAIR", _("Retour de réparation")


class StockMovement(BaseModel):
    """Mouvement de stock, immuable (grand livre) ; quantité signée en unité de sortie."""

    item_stock = models.ForeignKey(
        ItemStock,
        verbose_name=_("ligne de stock"),
        on_delete=models.PROTECT,
        related_name="movements",
    )
    movement_type = models.CharField(_("type"), max_length=20, choices=MovementType.choices)
    quantity = models.DecimalField(_("quantité"), **QTY)
    unit_cost = models.DecimalField(_("coût unitaire"), **UNIT_COST)
    total_cost = models.DecimalField(_("coût total"), **MONEY)
    qty_after = models.DecimalField(_("solde après"), **QTY)
    average_cost_after = models.DecimalField(_("CUMP après"), **UNIT_COST)
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    work_order_part = models.ForeignKey(
        "work.WorkOrderPart",
        verbose_name=_("pièce d'OT"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    asset = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    cost_center = models.ForeignKey(
        "core.CostCenter",
        verbose_name=_("centre de coût"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="stock_movements",
    )
    lot = models.ForeignKey(
        Lot,
        verbose_name=_("lot"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="movements",
    )
    bin = models.ForeignKey(
        Bin,
        verbose_name=_("emplacement"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="movements",
    )
    transfer_group = models.UUIDField(_("transfert"), null=True, blank=True)
    # Lot 20.1 (E74) : un mouvement d'un article sérialisé porte autant d'unités que sa quantité.
    serial_units = models.ManyToManyField(
        "inventory.SerialUnit",
        verbose_name=_("unités"),
        related_name="movements",
        blank=True,
    )
    reason = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("motif"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    comment = models.CharField(_("commentaire"), max_length=250, blank=True)
    performed_by = models.ForeignKey(
        "core.User",
        verbose_name=_("par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    performed_at = models.DateTimeField(_("le"), db_index=True)

    class Meta:
        verbose_name = _("mouvement de stock")
        verbose_name_plural = _("mouvements de stock")
        ordering = ["-performed_at", "-created_at"]
        permissions = [
            ("receive_stock", _("Entrer du stock hors commande")),
            ("issue_stock", _("Sortir du stock")),
            ("transfer_stock", _("Transférer entre magasins")),
            ("adjust_stock", _("Ajuster et mettre au rebut")),
        ]
        constraints = [
            # Règle 7 : une sortie est imputée à un OT et sa machine, ou à un centre de coût.
            models.CheckConstraint(
                condition=~Q(movement_type="ISSUE")
                | Q(cost_center__isnull=False)
                | (Q(work_order__isnull=False) & Q(asset__isnull=False)),
                name="rule_07_issue_imputed",
            )
        ]

    def __str__(self) -> str:
        return f"{self.movement_type} {self.quantity}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Un mouvement de stock ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Un mouvement de stock ne se supprime pas.")


class StockoutEvent(BaseModel):
    """Rupture : une sortie demandée qui n'a pas pu être servie en totalité (taux de service)."""

    item_stock = models.ForeignKey(
        ItemStock,
        verbose_name=_("ligne de stock"),
        on_delete=models.CASCADE,
        related_name="stockouts",
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="stockouts",
    )
    requested_qty = models.DecimalField(_("quantité demandée"), **QTY)
    available_qty = models.DecimalField(_("quantité disponible"), **QTY)
    occurred_at = models.DateTimeField(_("le"))
    resolved_at = models.DateTimeField(_("résolue le"), null=True, blank=True)

    class Meta:
        verbose_name = _("rupture")
        verbose_name_plural = _("ruptures")
        ordering = ["-occurred_at"]


class ReservationStatus(models.TextChoices):
    ACTIVE = "ACTIVE", _("Active")
    CONSUMED = "CONSUMED", _("Consommée")
    RELEASED = "RELEASED", _("Libérée")


class Reservation(BaseModel):
    """Pièce d'un OT réservée dans un magasin (SPEC 10.3) : posée à l'approbation, consommée à la
    sortie, libérée à la clôture ou à l'annulation."""

    item_stock = models.ForeignKey(
        ItemStock,
        verbose_name=_("ligne de stock"),
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    work_order_part = models.ForeignKey(
        "work.WorkOrderPart",
        verbose_name=_("pièce d'OT"),
        on_delete=models.CASCADE,
        related_name="reservations",
    )
    quantity = models.DecimalField(_("quantité"), **QTY)
    needed_on = models.DateField(_("besoin le"), null=True, blank=True)
    status = models.CharField(
        _("statut"),
        max_length=10,
        choices=ReservationStatus.choices,
        default=ReservationStatus.ACTIVE,
    )

    class Meta:
        verbose_name = _("réservation")
        verbose_name_plural = _("réservations")
        ordering = ["needed_on", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["work_order_part"],
                condition=Q(status="ACTIVE"),
                name="uniq_active_reservation_per_part",
            )
        ]
