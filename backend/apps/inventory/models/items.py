from django.db import models
from django.db.models import Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel, SoftDeleteModel


class ItemCriticality(models.TextChoices):
    VITAL = "VITAL", _("Vitale")
    IMPORTANT = "IMPORTANT", _("Importante")
    STANDARD = "STANDARD", _("Standard")


class StockPolicy(models.TextChoices):
    STOCKED = "STOCKED", _("Stockée")
    NON_STOCKED = "NON_STOCKED", _("Non stockée")


class SupplyPolicy(models.TextChoices):
    """Politique d'approvisionnement de l'article (lot 11.1), choisie par le magasinier."""

    JUST_IN_TIME = "JUST_IN_TIME", _("Juste-à-temps")
    CALENDAR = "CALENDAR", _("Méthode calendaire")
    REORDER_POINT = "REORDER_POINT", _("Point de commande")
    ON_DEMAND = "ON_DEMAND", _("À la demande")


class Tracking(models.TextChoices):
    NONE = "NONE", _("Aucune")
    LOT = "LOT", _("Par lot")
    SERIAL = "SERIAL", _("Par n° de série")


class ReviewStatus(models.TextChoices):
    OK = "OK", _("À jour")
    TO_REVIEW = "TO_REVIEW", _("À revoir")


class Item(BaseModel, SoftDeleteModel):
    """Article du catalogue de pièces de rechange (SPEC 10.1), commun à l'organisation."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="items",
    )
    code = models.CharField(_("code"), max_length=40)
    name = models.CharField(_("désignation"), max_length=250)
    category = models.ForeignKey(
        "inventory.ItemCategory",
        verbose_name=_("sous-famille"),
        on_delete=models.PROTECT,
        related_name="items",
    )
    stock_unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité de sortie"),
        on_delete=models.PROTECT,
        related_name="+",
    )
    purchase_unit = models.ForeignKey(
        "core.UnitOfMeasure",
        verbose_name=_("unité d'achat"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="+",
    )
    purchase_factor = models.DecimalField(
        _("unités de sortie par unité d'achat"), max_digits=12, decimal_places=3, default=1
    )
    attributes = models.JSONField(_("caractéristiques"), default=dict, blank=True)
    criticality = models.CharField(
        _("criticité"),
        max_length=10,
        choices=ItemCriticality.choices,
        default=ItemCriticality.STANDARD,
    )
    is_strategic = models.BooleanField(_("stratégique"), default=False)
    is_consumable = models.BooleanField(_("consommable"), default=False)
    is_repairable = models.BooleanField(_("réparable"), default=False)
    stock_policy = models.CharField(
        _("mode de gestion"),
        max_length=12,
        choices=StockPolicy.choices,
        default=StockPolicy.STOCKED,
    )
    tracking = models.CharField(
        _("traçabilité"), max_length=10, choices=Tracking.choices, default=Tracking.NONE
    )
    has_expiry = models.BooleanField(_("date de péremption"), default=False)
    shelf_life_days = models.PositiveIntegerField(
        _("durée de conservation (jours)"), null=True, blank=True
    )
    storage_conditions = models.TextField(_("conditions de stockage"), blank=True)
    reference_cost = models.DecimalField(
        _("coût de référence"), max_digits=14, decimal_places=3, null=True, blank=True
    )
    review_status = models.CharField(
        _("révision"), max_length=10, choices=ReviewStatus.choices, default=ReviewStatus.OK
    )
    review_reason = models.TextField(_("motif de la révision"), blank=True)
    # Politique d'approvisionnement et fréquence de comptage (lot 11.1) : vides tant que
    # l'utilisateur suit la proposition de la classification.
    supply_policy = models.CharField(
        _("politique d'approvisionnement"),
        max_length=20,
        choices=SupplyPolicy.choices,
        blank=True,
    )
    supply_policy_confirmed_at = models.DateTimeField(
        _("politique confirmée le"), null=True, blank=True
    )
    supply_policy_confirmed_by = models.ForeignKey(
        "core.User",
        verbose_name=_("politique confirmée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    count_frequency_days = models.PositiveSmallIntegerField(
        _("fréquence de comptage (jours)"), null=True, blank=True
    )

    class Meta:
        verbose_name = _("article")
        verbose_name_plural = _("articles")
        ordering = ["code"]
        permissions = [
            ("set_supply_policy", _("Régler la politique d'approvisionnement")),
        ]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "organisation",
                condition=Q(deleted_at__isnull=True),
                name="inventory_item_code_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.name}"
