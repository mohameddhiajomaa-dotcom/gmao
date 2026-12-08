from decimal import Decimal

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .assets import Asset


class RemovalDestination(models.TextChoices):
    STOCK = "STOCK", _("Retour en stock")
    REPAIR = "REPAIR", _("À réparer")
    SCRAP = "SCRAP", _("Rebut")


class MountingHistory(BaseModel):
    """Période de montage d'une pièce sur un nœud composant (SPEC 3.4, règle 5, lot 12.1).

    Composant non sérialisé : la ligne n'a pas d'unité (phase 3) ni de compteurs (phase 2B). Un
    remplacement ferme la ligne ouverte (dépose, motif) et en ouvre une nouvelle (pose), liée à la
    précédente par `replaces`. Les OT sont désignés par chaîne (clé « vers le haut »)."""

    asset = models.ForeignKey(
        Asset, verbose_name=_("composant"), on_delete=models.CASCADE, related_name="mountings"
    )
    machine = models.ForeignKey(
        Asset, verbose_name=_("machine"), on_delete=models.PROTECT, related_name="+"
    )
    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mountings",
    )
    quantity = models.DecimalField(
        _("quantité"), max_digits=12, decimal_places=3, default=Decimal(1)
    )
    mounted_at = models.DateTimeField(_("posé le"), null=True, blank=True)
    removed_at = models.DateTimeField(_("déposé le"), null=True, blank=True)
    removal_reason = models.ForeignKey(
        "core.LookupValue",
        verbose_name=_("motif de dépose"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    removal_comment = models.TextField(_("remarque de dépose"), blank=True)
    mount_work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT de pose"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mountings",
    )
    removal_work_order = models.ForeignKey(
        "work.WorkOrder",
        verbose_name=_("OT de dépose"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="removals",
    )
    work_order_part = models.ForeignKey(
        "work.WorkOrderPart",
        verbose_name=_("pièce d'OT"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mountings",
    )
    # Lot 15 (D17) : compteur de la machine à la pose et à la dépose, usage pendant le montage.
    meter_at_mount = models.DecimalField(
        _("compteur à la pose"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    meter_at_removal = models.DecimalField(
        _("compteur à la dépose"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    usage = models.DecimalField(
        _("usage pendant le montage"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    # Lot 20.1 (E74) : unité sérialisée posée, destination de l'unité déposée, usage du composant
    # au départ de la pose (usage depuis réparation de l'unité, 0 sinon).
    serial_unit = models.ForeignKey(
        "inventory.SerialUnit",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="mountings",
    )
    removal_destination = models.CharField(
        _("destination de l'unité déposée"),
        max_length=6,
        choices=RemovalDestination.choices,
        blank=True,
    )
    usage_at_mount = models.DecimalField(
        _("usage au départ de la pose"), max_digits=14, decimal_places=1, null=True, blank=True
    )
    replaces = models.OneToOneField(
        "self",
        verbose_name=_("remplace"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="replaced_by",
    )

    class Meta:
        verbose_name = _("pose ou dépose")
        verbose_name_plural = _("poses et déposes")
        ordering = [models.F("mounted_at").desc(nulls_last=True), "-created_at"]
        default_permissions = ()  # droits de la machine
        indexes = [
            models.Index(fields=["machine", "-mounted_at"], name="assets_mounting_machine"),
        ]
        constraints = [
            models.UniqueConstraint(
                fields=["asset"],
                condition=Q(removed_at__isnull=True),
                name="assets_mounting_one_open",
            ),
            models.UniqueConstraint(
                fields=["serial_unit"],
                condition=Q(removed_at__isnull=True, serial_unit__isnull=False),
                name="assets_mounting_unit_one_open",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.asset_id} · {self.item_id} ({self.mounted_at})"
