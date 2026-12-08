"""Réparations des unités sérialisées (SPEC 3.3, lot 20.2, E75).

Cycle *déposée (ou en stock) → en réparation → en stock réparée*. Une réparation interne passe par
un OT « Réparation de pièce » ; une réparation externe par une ligne de BC adressée au réparateur.
Le coût de la réparation reste sur la réparation (Q14) : l'unité revient au CUMP de l'article."""

from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class RepairType(models.TextChoices):
    INTERNAL = "INTERNAL", _("Interne")
    EXTERNAL = "EXTERNAL", _("Externe")


class RepairStatus(models.TextChoices):
    IN_REPAIR = "IN_REPAIR", _("En réparation")
    CLOSED = "CLOSED", _("Close")
    CANCELLED = "CANCELLED", _("Annulée")


class RepairResult(models.TextChoices):
    REPAIRED = "REPAIRED", _("Réparée")
    UNREPAIRED = "UNREPAIRED", _("Non réparée")
    SCRAPPED = "SCRAPPED", _("Mise au rebut")


class ComponentRepair(BaseModel):
    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    code = models.CharField(_("code"), max_length=30)
    serial_unit = models.ForeignKey(
        "inventory.SerialUnit",
        verbose_name=_("unité"),
        on_delete=models.PROTECT,
        related_name="repairs",
    )
    removal = models.ForeignKey(
        "assets.MountingHistory",
        verbose_name=_("dépose d'origine"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    repair_type = models.CharField(_("type"), max_length=10, choices=RepairType.choices)
    status = models.CharField(
        _("statut"), max_length=10, choices=RepairStatus.choices, default=RepairStatus.IN_REPAIR
    )
    origin_state = models.CharField(_("état avant l'envoi"), max_length=12)
    repairer = models.ForeignKey(
        "core.Company",
        verbose_name=_("réparateur"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    work_order = models.OneToOneField(
        "work.WorkOrder",
        verbose_name=_("OT de réparation"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="component_repair",
    )
    purchase_order_line = models.OneToOneField(
        "purchasing.PurchaseOrderLine",
        verbose_name=_("ligne de BC de réparation"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="component_repair",
    )
    warehouse = models.ForeignKey(
        "inventory.Warehouse",
        verbose_name=_("magasin de retour"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    sent_at = models.DateTimeField(_("envoyée le"))
    expected_return_on = models.DateField(_("retour prévu"), null=True, blank=True)
    returned_at = models.DateTimeField(_("revenue le"), null=True, blank=True)
    cost = models.DecimalField(
        _("coût (TND)"), max_digits=16, decimal_places=3, null=True, blank=True
    )
    result = models.CharField(
        _("résultat"), max_length=10, choices=RepairResult.choices, blank=True
    )
    failure_description = models.TextField(_("défaut constaté"), blank=True)
    diagnosis = models.TextField(_("diagnostic"), blank=True)

    class Meta:
        verbose_name = _("réparation")
        verbose_name_plural = _("réparations")
        ordering = ["-sent_at", "-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["serial_unit"],
                condition=Q(status="IN_REPAIR"),
                name="work_repair_one_open_per_unit",
            ),
            models.UniqueConstraint(fields=["organisation", "code"], name="work_repair_code_uniq"),
        ]

    def __str__(self) -> str:
        return self.code
