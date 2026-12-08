"""Seuils de réapprovisionnement d'une ligne de stock (SPEC 10.4, D19, lot 11.3, E42).

La méthode (point de commande, calendaire, juste-à-temps, à la demande) est portée par l'article
(lot 11.1) ; les seuils le sont par magasin. `computed` garde la dernière proposition ; les
valeurs appliquées ne changent que quand le magasinier applique ou force."""

from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

QTY = {"max_digits": 14, "decimal_places": 3, "null": True, "blank": True}


class OrderQtyRule(models.TextChoices):
    EOQ = "EOQ", _("Quantité économique (Wilson)")
    FIXED = "FIXED", _("Quantité fixe")
    UP_TO_MAX = "UP_TO_MAX", _("Jusqu'au stock max")


class DemandModel(models.TextChoices):
    NORMAL = "NORMAL", _("Loi normale")
    POISSON = "POISSON", _("Loi de Poisson")


class ReplenishmentPolicy(BaseModel):
    item_stock = models.OneToOneField(
        "inventory.ItemStock",
        verbose_name=_("ligne de stock"),
        on_delete=models.CASCADE,
        related_name="replenishment",
    )
    min_qty = models.DecimalField(_("stock min"), **QTY)
    max_qty = models.DecimalField(_("stock max"), **QTY)
    safety_stock = models.DecimalField(_("stock de sécurité"), **QTY)
    reorder_point = models.DecimalField(_("point de commande"), **QTY)
    order_up_to = models.DecimalField(_("niveau de recomplètement"), **QTY)
    review_period_days = models.PositiveSmallIntegerField(
        _("période de revue (jours)"), null=True, blank=True
    )
    order_qty_rule = models.CharField(
        _("quantité commandée"),
        max_length=10,
        choices=OrderQtyRule.choices,
        default=OrderQtyRule.EOQ,
    )
    fixed_order_qty = models.DecimalField(_("quantité fixe"), **QTY)
    eoq = models.DecimalField(_("quantité de Wilson"), **QTY)
    service_level = models.DecimalField(
        _("taux de service"), max_digits=4, decimal_places=3, null=True, blank=True
    )
    demand_model = models.CharField(
        _("modèle de demande"),
        max_length=10,
        choices=DemandModel.choices,
        default=DemandModel.NORMAL,
    )
    computed = models.JSONField(_("proposition"), default=dict, blank=True)
    computed_at = models.DateTimeField(_("calculée le"), null=True, blank=True)
    is_manual = models.BooleanField(_("valeurs forcées"), default=False)
    applied_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("appliquée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    applied_at = models.DateTimeField(_("appliquée le"), null=True, blank=True)
    last_reviewed_on = models.DateField(_("dernière revue"), null=True, blank=True)
    safety_alert_at = models.DateTimeField(_("alerte stock de sécurité le"), null=True, blank=True)

    class Meta:
        verbose_name = _("seuils de réapprovisionnement")
        verbose_name_plural = _("seuils de réapprovisionnement")

    def __str__(self) -> str:
        return f"{self.item_stock_id}"
