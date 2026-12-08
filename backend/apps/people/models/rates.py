from datetime import date
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel

from .organisation import EmployeeCategory


class RateSource(models.TextChoices):
    """Origine d'un taux horaire (D25)."""

    MANUAL = "MANUAL", _("Saisie")
    CONTRACT = "CONTRACT", _("Contrat de travail")
    ERP = "ERP", _("ERP")


class RateBasis(models.TextChoices):
    """Taux appliqué à un pointage (E56) : individuel, coût standard du métier en secours, aucun."""

    INDIVIDUAL = "INDIVIDUAL", _("Taux individuel")
    STANDARD = "STANDARD", _("Coût standard")
    NONE = "NONE", _("Sans taux")


class DatedRate(BaseModel):
    """Taux horaire daté : une période `[valid_from, valid_to]`, `valid_to` vide = sans fin.
    Pas de suppression logique : l'historique des périodes reste."""

    hourly_cost = models.DecimalField(
        _("coût horaire"),
        max_digits=14,
        decimal_places=3,
        validators=[MinValueValidator(Decimal("0.001"))],
    )
    valid_from = models.DateField(_("date d'effet"))
    valid_to = models.DateField(_("fin"), null=True, blank=True)
    source = models.CharField(
        _("source"), max_length=10, choices=RateSource.choices, default=RateSource.MANUAL
    )
    external_ref = models.CharField(_("référence externe"), max_length=50, blank=True)

    class Meta:
        abstract = True

    def covers(self, day: date) -> bool:
        return self.valid_from <= day and (self.valid_to is None or self.valid_to >= day)

    @property
    def is_current(self) -> bool:
        return self.covers(timezone.localdate())


def _period_constraints(prefix: str) -> list:
    return [
        models.CheckConstraint(condition=Q(hourly_cost__gt=0), name=f"{prefix}_positive_cost"),
        models.CheckConstraint(
            condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
            name=f"{prefix}_ordered_period",
        ),
    ]


class LaborRate(DatedRate):
    """Coût horaire standard d'un métier et d'une catégorie : il valorise les heures d'une
    personne sans taux individuel (D25, E56) et les besoins sans intervenant nommé."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="labor_rates",
    )
    trade = models.ForeignKey(
        "people.Trade",
        verbose_name=_("métier"),
        on_delete=models.PROTECT,
        related_name="labor_rates",
    )
    category = models.CharField(_("catégorie"), max_length=20, choices=EmployeeCategory.choices)

    class Meta:
        verbose_name = _("coût horaire standard")
        verbose_name_plural = _("coûts horaires standard")
        ordering = ["trade__code", "category", "-valid_from"]
        constraints = [
            models.UniqueConstraint(
                fields=["trade", "category", "valid_from"], name="people_laborrate_unique_start"
            ),
            *_period_constraints("people_laborrate"),
        ]

    def __str__(self) -> str:
        return f"{self.trade} · {self.get_category_display()} · {self.valid_from}"


class EmployeeRate(DatedRate):
    """Taux horaire individuel (donnée sensible, administrateur seulement) ; il valorise les
    heures d'OT de la personne (E56, montants réservés à `work.view_labor_cost`). Hors du journal
    d'audit général : sa trace est le journal d'accès (E31)."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.CASCADE,
        related_name="rates",
    )

    class Meta:
        verbose_name = _("taux horaire individuel")
        verbose_name_plural = _("taux horaires individuels")
        ordering = ["-valid_from"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "valid_from"], name="people_employeerate_unique_start"
            ),
            *_period_constraints("people_employeerate"),
        ]

    def __str__(self) -> str:
        return f"{self.employee} · {self.valid_from}"
