"""Temps de travail du personnel (lot 13.1) : postes, calendriers et rotations, jours fériés,
absences et heures supplémentaires. La capacité n'est pas stockée : elle se calcule
(`people.services.availability`)."""

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.db.models.functions import Upper
from django.utils.translation import gettext_lazy as _
from django_countries.fields import CountryField

from apps.common.models import BaseModel, SoftDeleteModel

OFF = "OFF"


class Regime(models.TextChoices):
    DAY = "DAY", _("Journée")
    TWO_SHIFTS = "TWO_SHIFTS", _("2×8")
    THREE_SHIFTS = "THREE_SHIFTS", _("3×8")
    CUSTOM = "CUSTOM", _("Cycle libre")


class ShiftType(BaseModel, SoftDeleteModel):
    """Poste d'un site : journée, matin, après-midi, nuit. Une fin ≤ début finit le lendemain."""

    site = models.ForeignKey(
        "core.Site", verbose_name=_("site"), on_delete=models.PROTECT, related_name="shift_types"
    )
    code = models.CharField(_("code"), max_length=10)
    label = models.CharField(_("libellé"), max_length=100)
    start_time = models.TimeField(_("début"))
    end_time = models.TimeField(_("fin"))
    paid_hours = models.DecimalField(_("heures payées"), max_digits=4, decimal_places=2)

    class Meta:
        verbose_name = _("poste")
        verbose_name_plural = _("postes")
        ordering = ["start_time", "code"]
        constraints = [
            models.UniqueConstraint(
                Upper("code"),
                "site",
                condition=Q(deleted_at__isnull=True),
                name="people_shifttype_code_uniq",
            ),
            models.CheckConstraint(
                condition=Q(paid_hours__gt=0), name="people_shifttype_positive_hours"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.code} — {self.label}"

    @property
    def crosses_midnight(self) -> bool:
        return self.end_time <= self.start_time


class WorkCalendar(BaseModel, SoftDeleteModel):
    """Calendrier de travail : un cycle de `cycle_days` jours, un code de poste (ou `OFF`) par
    jour. Affecté à des équipes ou à des personnes, avec un décalage de cycle (rotation)."""

    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        related_name="work_calendars",
    )
    name = models.CharField(_("nom"), max_length=150)
    regime = models.CharField(_("régime"), max_length=20, choices=Regime.choices)
    cycle_days = models.PositiveSmallIntegerField(_("durée du cycle (jours)"))
    pattern = models.JSONField(_("motif du cycle"), default=list)

    class Meta:
        verbose_name = _("calendrier de travail")
        verbose_name_plural = _("calendriers de travail")
        ordering = ["name"]
        constraints = [
            models.CheckConstraint(
                condition=Q(cycle_days__gte=1) & Q(cycle_days__lte=56),
                name="people_workcalendar_cycle_range",
            )
        ]

    def __str__(self) -> str:
        return self.name


class CalendarAssignment(BaseModel):
    """Calendrier d'une équipe ou d'une personne sur une période ; `cycle_start` = jour 1 du
    cycle. Une nouvelle affectation ferme la précédente la veille (comme les taux, E31)."""

    work_calendar = models.ForeignKey(
        WorkCalendar,
        verbose_name=_("calendrier"),
        on_delete=models.PROTECT,
        related_name="assignments",
    )
    team = models.ForeignKey(
        "people.Team",
        verbose_name=_("équipe"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="calendar_assignments",
    )
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="calendar_assignments",
    )
    cycle_start = models.DateField(_("début du cycle"))
    valid_from = models.DateField(_("date d'effet"))
    valid_to = models.DateField(_("fin"), null=True, blank=True)

    class Meta:
        verbose_name = _("affectation de calendrier")
        verbose_name_plural = _("affectations de calendrier")
        ordering = ["-valid_from"]
        constraints = [
            models.CheckConstraint(
                condition=(Q(team__isnull=False) & Q(employee__isnull=True))
                | (Q(team__isnull=True) & Q(employee__isnull=False)),
                name="people_calendarassignment_one_target",
            ),
            models.CheckConstraint(
                condition=Q(valid_to__isnull=True) | Q(valid_to__gte=F("valid_from")),
                name="people_calendarassignment_ordered_period",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.work_calendar_id} · {self.valid_from}"

    def covers(self, day) -> bool:
        return self.valid_from <= day and (self.valid_to is None or self.valid_to >= day)


class Holiday(BaseModel):
    """Jour férié d'un pays (`site` vide) ou propre à un site."""

    organisation = models.ForeignKey(
        "core.Organisation",
        verbose_name=_("organisation"),
        on_delete=models.PROTECT,
        related_name="holidays",
    )
    country = CountryField(_("pays"))
    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="holidays",
    )
    day = models.DateField(_("jour"))
    name = models.CharField(_("nom"), max_length=150)

    class Meta:
        verbose_name = _("jour férié")
        verbose_name_plural = _("jours fériés")
        ordering = ["day"]
        constraints = [
            models.UniqueConstraint(
                "organisation",
                "country",
                "site",
                "day",
                nulls_distinct=False,
                name="people_holiday_day_uniq",
            )
        ]

    def __str__(self) -> str:
        return f"{self.day} — {self.name}"


class AbsenceType(models.TextChoices):
    LEAVE = "LEAVE", _("Congé")
    TRAINING = "TRAINING", _("Formation")
    ABSENCE = "ABSENCE", _("Absence")
    OTHER = "OTHER", _("Autre")


class Absence(BaseModel, SoftDeleteModel):
    """Absence générique, sans aucune information médicale (SPEC 9.3)."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="absences",
    )
    starts_at = models.DateTimeField(_("début"))
    ends_at = models.DateTimeField(_("fin"))
    absence_type = models.CharField(_("type"), max_length=10, choices=AbsenceType.choices)
    comment = models.TextField(_("remarque"), blank=True)

    class Meta:
        verbose_name = _("absence")
        verbose_name_plural = _("absences")
        ordering = ["-starts_at"]
        permissions = [("manage_team_absence", _("Gérer les absences de son équipe"))]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="people_absence_ordered"
            )
        ]
        indexes = [models.Index(fields=["employee", "starts_at"], name="people_absence_emp_idx")]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.starts_at:%Y-%m-%d}"


class OvertimeStatus(models.TextChoices):
    PENDING = "PENDING", _("En attente")
    APPROVED = "APPROVED", _("Approuvées")
    REJECTED = "REJECTED", _("Refusées")


class Overtime(BaseModel):
    """Heures supplémentaires : elles comptent dans la capacité une fois approuvées."""

    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="overtime",
    )
    starts_at = models.DateTimeField(_("début"))
    ends_at = models.DateTimeField(_("fin"))
    reason = models.TextField(_("motif"), blank=True)
    status = models.CharField(
        _("statut"), max_length=10, choices=OvertimeStatus.choices, default=OvertimeStatus.PENDING
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name=_("décidé par"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    decided_at = models.DateTimeField(_("décidé le"), null=True, blank=True)

    class Meta:
        verbose_name = _("heures supplémentaires")
        verbose_name_plural = _("heures supplémentaires")
        ordering = ["-starts_at"]
        permissions = [
            ("approve_overtime", _("Approuver les heures supplémentaires")),
            ("manage_team_overtime", _("Saisir les heures supplémentaires de son équipe")),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="people_overtime_ordered"
            )
        ]

    def __str__(self) -> str:
        return f"{self.employee_id} · {self.starts_at:%Y-%m-%d}"


class OnCallShift(BaseModel):
    """Tour d'astreinte d'un site (lot 13.2) : une seule personne d'astreinte à la fois."""

    site = models.ForeignKey(
        "core.Site",
        verbose_name=_("site"),
        on_delete=models.PROTECT,
        related_name="on_call_shifts",
    )
    employee = models.ForeignKey(
        "people.Employee",
        verbose_name=_("personne"),
        on_delete=models.PROTECT,
        related_name="on_call_shifts",
    )
    team = models.ForeignKey(
        "people.Team",
        verbose_name=_("équipe"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="on_call_shifts",
    )
    starts_at = models.DateTimeField(_("début"))
    ends_at = models.DateTimeField(_("fin"))
    contact_phone = models.CharField(_("téléphone d'astreinte"), max_length=30, blank=True)

    class Meta:
        verbose_name = _("astreinte")
        verbose_name_plural = _("astreintes")
        ordering = ["starts_at"]
        constraints = [
            models.CheckConstraint(
                condition=Q(ends_at__gt=F("starts_at")), name="people_oncallshift_ordered"
            )
        ]
        indexes = [models.Index(fields=["site", "starts_at"], name="people_oncall_site_idx")]

    def __str__(self) -> str:
        return f"{self.site_id} · {self.starts_at:%Y-%m-%d}"

    @property
    def phone(self) -> str:
        return self.contact_phone or self.employee.work_phone
