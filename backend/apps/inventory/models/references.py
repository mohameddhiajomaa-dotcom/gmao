from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class ReferenceType(models.TextChoices):
    OEM = "OEM", _("Fabricant d'origine (OEM)")
    MACHINE_BUILDER = "MACHINE_BUILDER", _("Constructeur de la machine")
    SUPPLIER = "SUPPLIER", _("Fournisseur")
    OTHER = "OTHER", _("Autre")


class ItemReference(BaseModel):
    """Référence d'un article chez un fabricant, un constructeur ou un fournisseur (SPEC 10.1).

    La référence interne est le code de l'article.
    """

    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.CASCADE,
        related_name="references",
    )
    reference_type = models.CharField(
        _("type de référence"), max_length=20, choices=ReferenceType.choices
    )
    company = models.ForeignKey(
        "core.Company",
        verbose_name=_("tiers"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="item_references",
    )
    reference = models.CharField(_("référence"), max_length=100)
    normalized = models.CharField(_("référence normalisée"), max_length=100, db_index=True)

    class Meta:
        verbose_name = _("référence d'article")
        verbose_name_plural = _("références d'articles")
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["item", "reference_type", "company", "normalized"],
                nulls_distinct=False,
                name="inventory_itemreference_uniq",
            )
        ]

    def __str__(self) -> str:
        return self.reference


class Interchangeability(models.TextChoices):
    TOTAL = "TOTAL", _("Totale")
    PARTIAL = "PARTIAL", _("Partielle")


class ItemEquivalence(BaseModel):
    """`equivalent_item` peut remplacer `item` ; à double sens, l'inverse aussi."""

    item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article"),
        on_delete=models.CASCADE,
        related_name="equivalences",
    )
    equivalent_item = models.ForeignKey(
        "inventory.Item",
        verbose_name=_("article équivalent"),
        on_delete=models.CASCADE,
        related_name="+",
    )
    interchangeability = models.CharField(
        _("interchangeabilité"), max_length=10, choices=Interchangeability.choices
    )
    two_way = models.BooleanField(_("dans les deux sens"), default=False)
    conditions = models.TextField(_("conditions"), blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("validée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    class Meta:
        verbose_name = _("équivalence")
        verbose_name_plural = _("équivalences")
        ordering = ["created_at"]
        default_permissions = ()  # droits de l'article
        constraints = [
            models.UniqueConstraint(
                fields=["item", "equivalent_item"], name="inventory_itemequivalence_uniq"
            )
        ]

    def __str__(self) -> str:
        return f"{self.item_id} → {self.equivalent_item_id}"
