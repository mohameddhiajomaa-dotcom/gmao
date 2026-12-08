"""Formations (lot 24.1, SPEC 9.6, règle 20) : plan annuel par site, participations, budget."""

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class TrainingStatus(models.TextChoices):
    PLANNED = "PLANNED", _("Prévue")
    DONE = "DONE", _("Réalisée")
    CANCELLED = "CANCELLED", _("Annulée")


class TrainingResult(models.TextChoices):
    PENDING = "PENDING", _("À évaluer")
    PASSED = "PASSED", _("Réussie")
    FAILED = "FAILED", _("Échouée")
    ATTENDED = "ATTENDED", _("Présence")


class Training(BaseModel):
    """Une session de formation : prévue au plan d'une année, réalisée ou annulée. Une compétence
    (avec un niveau visé) et/ou un type d'habilitation peuvent être visés (règle 20)."""

    organisation = models.ForeignKey(
        "core.Organisation", verbose_name=_("organisation"), on_delete=models.PROTECT
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="trainings"
    )
    title = models.CharField(_("intitulé"), max_length=200)
    provider = models.ForeignKey(
        "core.Company",
        verbose_name=_("organisme"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="trainings",
    )
    provider_name = models.CharField(_("organisme (texte)"), max_length=150, blank=True)
    plan_year = models.PositiveSmallIntegerField(_("année du plan"))
    starts_on = models.DateField(_("début"))
    ends_on = models.DateField(_("fin"), null=True, blank=True)
    duration_hours = models.DecimalField(_("durée (h)"), max_digits=6, decimal_places=2)
    cost = models.DecimalField(_("coût"), max_digits=12, decimal_places=3, default=0)
    status = models.CharField(
        _("statut"), max_length=10, choices=TrainingStatus.choices, default=TrainingStatus.PLANNED
    )
    skill = models.ForeignKey(
        "people.Skill",
        verbose_name=_("compétence visée"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="trainings",
    )
    target_level = models.PositiveSmallIntegerField(_("niveau visé"), null=True, blank=True)
    certification_type = models.ForeignKey(
        "people.CertificationType",
        verbose_name=_("habilitation visée"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="trainings",
    )
    notes = models.TextField(_("notes"), blank=True)

    class Meta:
        verbose_name = _("formation")
        verbose_name_plural = _("formations")
        ordering = ["-starts_on", "title"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_on__isnull=True) | Q(ends_on__gte=F("starts_on")),
                name="people_training_dates",
            ),
            models.CheckConstraint(
                condition=Q(target_level__isnull=True)
                | Q(target_level__gte=1, target_level__lte=4),
                name="people_training_target_level",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.title} ({self.starts_on:%d/%m/%Y})"

    @property
    def finished_on(self):
        return self.ends_on or self.starts_on


class TrainingParticipation(BaseModel):
    """Inscription d'une personne ; la validation (une fois) applique la règle 20."""

    training = models.ForeignKey(
        Training,
        verbose_name=_("formation"),
        on_delete=models.CASCADE,
        related_name="participations",
    )
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="training_participations",
    )
    result = models.CharField(
        _("résultat"), max_length=10, choices=TrainingResult.choices, default=TrainingResult.PENDING
    )
    evaluation = models.PositiveSmallIntegerField(_("évaluation (1 à 5)"), null=True, blank=True)
    comment = models.TextField(_("commentaire"), blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("validée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    validated_at = models.DateTimeField(_("validée le"), null=True, blank=True)
    applied = models.CharField(_("effet (règle 20)"), max_length=300, blank=True)

    class Meta:
        verbose_name = _("participation à une formation")
        verbose_name_plural = _("participations aux formations")
        ordering = ["training", "employee__last_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["training", "employee"], name="people_trainingparticipation_uniq"
            ),
            models.CheckConstraint(
                condition=Q(evaluation__isnull=True) | Q(evaluation__gte=1, evaluation__lte=5),
                name="people_trainingparticipation_evaluation",
            ),
        ]
        permissions = [
            ("validate_trainingparticipation", _("Valider les participations (règle 20)"))
        ]

    def __str__(self) -> str:
        return f"{self.employee} — {self.training}"


class TrainingBudget(BaseModel):
    """Budget de formation d'un site pour une année (TND)."""

    organisation = models.ForeignKey(
        "core.Organisation", verbose_name=_("organisation"), on_delete=models.PROTECT
    )
    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="+"
    )
    year = models.PositiveSmallIntegerField(_("année"))
    amount = models.DecimalField(_("montant"), max_digits=12, decimal_places=3)

    class Meta:
        verbose_name = _("budget de formation")
        verbose_name_plural = _("budgets de formation")
        ordering = ["-year"]
        constraints = [
            models.UniqueConstraint(fields=["site", "year"], name="people_trainingbudget_uniq")
        ]

    def __str__(self) -> str:
        return f"{self.site} {self.year}"
