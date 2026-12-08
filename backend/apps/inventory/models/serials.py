"""Unités sérialisées et leur journal (SPEC 3.3, 10.1, lot 20.1, E74).

Une unité est l'exemplaire physique d'un article suivi par n° de série. Seul
`inventory.services.serials` change son état ; chaque changement écrit un événement immuable.
Invariant : dans chaque magasin, le nombre d'unités « en stock » égale le physique."""

from decimal import Decimal

from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

USAGE = {"max_digits": 14, "decimal_places": 1}


class SerialState(models.TextChoices):
    IN_STOCK = "IN_STOCK", _("En stock")
    MOUNTED = "MOUNTED", _("Montée")
    REMOVED = "REMOVED", _("Déposée, à réparer")
    IN_REPAIR = "IN_REPAIR", _("En réparation")
    MISSING = "MISSING", _("Introuvable")
    RETURNED = "RETURNED", _("Retournée au fournisseur")
    SCRAPPED = "SCRAPPED", _("Au rebut")


# Unités qui ne comptent plus (fin de vie ou partie chez le fournisseur).
GONE_STATES = frozenset({SerialState.SCRAPPED, SerialState.RETURNED})


class SerialCondition(models.TextChoices):
    NEW = "NEW", _("Neuve")
    REPAIRED = "REPAIRED", _("Réparée")
    USED = "USED", _("D'occasion")


class UsageUnit(models.TextChoices):
    HOURS = "HOURS", _("heures")
    CYCLES = "CYCLES", _("cycles")


class SerialEventType(models.TextChoices):
    RECEIVED = "RECEIVED", _("Entrée en stock")
    CONVERTED = "CONVERTED", _("Reprise du stock")
    DECLARED = "DECLARED", _("Unité déclarée")
    MOUNTED = "MOUNTED", _("Posée")
    REMOVED = "REMOVED", _("Déposée")
    RETURNED_TO_STOCK = "RETURNED_TO_STOCK", _("Remise en stock")
    TRANSFERRED = "TRANSFERRED", _("Transférée")
    MISSING = "MISSING", _("Introuvable à l'inventaire")
    FOUND = "FOUND", _("Retrouvée")
    SCRAPPED = "SCRAPPED", _("Mise au rebut")
    RETURNED_TO_SUPPLIER = "RETURNED_TO_SUPPLIER", _("Retournée au fournisseur")
    SENT_TO_REPAIR = "SENT_TO_REPAIR", _("Envoyée en réparation")
    BACK_FROM_REPAIR = "BACK_FROM_REPAIR", _("Retour de réparation")
    EDITED = "EDITED", _("Fiche modifiée")


class SerialUnit(BaseModel):
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        related_name="serial_units",
    )
    serial_number = models.CharField(_("n° de série"), max_length=60)
    state = models.CharField(
        _("état"), max_length=12, choices=SerialState.choices, default=SerialState.IN_STOCK
    )
    condition = models.CharField(
        _("état d'usage"),
        max_length=10,
        choices=SerialCondition.choices,
        default=SerialCondition.NEW,
    )
    warehouse = models.ForeignKey(
        "inventory.Warehouse",
        verbose_name=_("magasin"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="serial_units",
    )
    # Site où se trouve l'unité (magasin, ou machine qui la porte ; dernier connu sinon) :
    # cloisonnement par site (règle 18).
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    supplier = models.ForeignKey(
        "core.Company",
        verbose_name=_("fournisseur"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    received_on = models.DateField(_("entrée le"), null=True, blank=True)
    warranty_end = models.DateField(_("fin de garantie"), null=True, blank=True)
    cumulative_usage = models.DecimalField(_("usage cumulé"), default=Decimal(0), **USAGE)
    usage_since_repair = models.DecimalField(
        _("usage depuis la dernière réparation"), default=Decimal(0), **USAGE
    )
    usage_unit = models.CharField(
        _("unité d'usage"), max_length=6, choices=UsageUnit.choices, blank=True
    )
    notes = models.TextField(_("remarques"), blank=True)

    class Meta:
        verbose_name = _("unité sérialisée")
        verbose_name_plural = _("unités sérialisées")
        ordering = ["item__code", "serial_number"]
        permissions = [("convert_serial", _("Passer un article au suivi par n° de série"))]
        indexes = [
            models.Index(fields=["item", "state"], name="inv_serial_item_state"),
            models.Index(fields=["warehouse", "state"], name="inv_serial_wh_state"),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("serial_number"), "item", name="inventory_serial_per_item_uniq"
            ),
            models.CheckConstraint(
                condition=(Q(state=SerialState.IN_STOCK) & Q(warehouse__isnull=False))
                | (~Q(state=SerialState.IN_STOCK) & Q(warehouse__isnull=True)),
                name="inventory_serial_warehouse_iff_in_stock",
            ),
        ]

    def __str__(self) -> str:
        return self.serial_number


class SerialUnitEvent(BaseModel):
    """Événement du journal d'une unité ; immuable."""

    unit = models.ForeignKey(
        SerialUnit, verbose_name=_("unité"), on_delete=models.CASCADE, related_name="events"
    )
    event_type = models.CharField(_("événement"), max_length=24, choices=SerialEventType.choices)
    at = models.DateTimeField(_("le"), db_index=True)
    by = models.ForeignKey(
        "core.User",
        verbose_name=_("par"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    from_state = models.CharField(
        _("état avant"), max_length=12, choices=SerialState.choices, blank=True
    )
    to_state = models.CharField(_("état après"), max_length=12, choices=SerialState.choices)
    warehouse = models.ForeignKey(
        "inventory.Warehouse",
        verbose_name=_("magasin"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    machine = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("machine"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    component = models.ForeignKey(
        "assets.Asset",
        verbose_name=_("composant"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    movement = models.ForeignKey(
        "inventory.StockMovement",
        verbose_name=_("mouvement"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    comment = models.CharField(_("remarque"), max_length=250, blank=True)

    class Meta:
        verbose_name = _("événement d'une unité")
        verbose_name_plural = _("événements des unités")
        ordering = ["-at", "-created_at"]
        default_permissions = ()  # droits de l'unité

    def __str__(self) -> str:
        return f"{self.unit_id} {self.event_type}"

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("Un événement d'unité ne se modifie pas.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("Un événement d'unité ne se supprime pas.")
