"""Feuilles de temps hebdomadaires (lot 24.2, SPEC 9.10, E79).

La feuille ne recopie pas les pointages d'OT (`TimeEntry`, seule source des heures d'OT) : elle
les lit pour sa semaine et y ajoute des lignes hors OT. Soumise ou validée, elle verrouille les
pointages de la personne sur la semaine."""

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _

from apps.common.models import BaseModel


class TimesheetStatus(models.TextChoices):
    DRAFT = "DRAFT", _("Brouillon")
    SUBMITTED = "SUBMITTED", _("Soumise")
    VALIDATED = "VALIDATED", _("Validée")
    REJECTED = "REJECTED", _("Refusée")


class TimesheetLineKind(models.TextChoices):
    TRAINING = "TRAINING", _("Formation")
    MEETING = "MEETING", _("Réunion")
    TRAVEL = "TRAVEL", _("Déplacement")
    OTHER = "OTHER", _("Autre")


class Timesheet(BaseModel):
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="timesheets",
    )
    week_start = models.DateField(_("semaine du"))
    status = models.CharField(
        _("statut"), max_length=10, choices=TimesheetStatus.choices, default=TimesheetStatus.DRAFT
    )
    total_hours = models.DecimalField(
        _("total (h)"), max_digits=6, decimal_places=2, null=True, blank=True
    )
    overtime_hours = models.DecimalField(
        _("au-delà du poste (h)"), max_digits=6, decimal_places=2, null=True, blank=True
    )
    submitted_at = models.DateTimeField(_("soumise le"), null=True, blank=True)
    validated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("décidée par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    validated_at = models.DateTimeField(_("décidée le"), null=True, blank=True)
    comment = models.TextField(_("motif du refus"), blank=True)

    class Meta:
        verbose_name = _("feuille de temps")
        verbose_name_plural = _("feuilles de temps")
        ordering = ["-week_start"]
        constraints = [
            models.UniqueConstraint(
                fields=["employee", "week_start"], name="work_timesheet_week_uniq"
            )
        ]
        permissions = [
            ("view_team_timesheet", _("Lire les feuilles de temps de son équipe")),
            ("fill_own_timesheet", _("Remplir et soumettre sa feuille de temps")),
            ("validate_timesheet", _("Valider les feuilles de temps du site")),
            ("validate_team_timesheet", _("Valider les feuilles de temps de son équipe")),
            ("view_individual_indicators", _("Voir les indicateurs individuels")),
            ("view_team_indicators", _("Voir les indicateurs d'équipe")),
        ]

    def __str__(self) -> str:
        return f"{self.employee} — {self.week_start:%d/%m/%Y}"


class TimesheetLine(BaseModel):
    """Temps hors OT (formation, réunion, déplacement…) d'un jour de la semaine."""

    timesheet = models.ForeignKey(
        Timesheet, verbose_name=_("feuille"), on_delete=models.CASCADE, related_name="lines"
    )
    day = models.DateField(_("jour"))
    kind = models.CharField(_("nature"), max_length=10, choices=TimesheetLineKind.choices)
    hours = models.DecimalField(
        _("heures"),
        max_digits=5,
        decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(24)],
    )
    comment = models.CharField(_("commentaire"), max_length=200, blank=True)

    class Meta:
        verbose_name = _("ligne de feuille de temps")
        verbose_name_plural = _("lignes de feuille de temps")
        ordering = ["day", "created_at"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(hours__gt=0, hours__lte=24), name="work_timesheetline_hours"
            )
        ]

    def __str__(self) -> str:
        return f"{self.day} {self.kind} {self.hours} h"
