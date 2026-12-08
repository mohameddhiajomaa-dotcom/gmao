"""Postes, calendriers de travail, affectations et jours fériés (lot 13.1).

Affectations : une nouvelle affectation d'une équipe ou d'une personne ferme la précédente la
veille de sa date d'effet ; tout autre chevauchement est refusé (comme les taux, E31)."""

from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.people.models import (
    OFF,
    CalendarAssignment,
    EmployeeStatus,
    Holiday,
    ShiftType,
    WorkCalendar,
)

# Fêtes tunisiennes à date fixe ; les fêtes religieuses (calendrier lunaire) se saisissent.
TUNISIAN_FIXED_HOLIDAYS = (
    (1, 1, "Jour de l'an"),
    (1, 14, "Fête de la Révolution et de la Jeunesse"),
    (3, 20, "Fête de l'Indépendance"),
    (4, 9, "Journée des Martyrs"),
    (5, 1, "Fête du Travail"),
    (7, 25, "Fête de la République"),
    (8, 13, "Fête de la Femme"),
    (10, 15, "Fête de l'Évacuation"),
)
FIXED_HOLIDAYS = {"TN": TUNISIAN_FIXED_HOLIDAYS}


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


@transaction.atomic
def save_shift_type(shift: ShiftType, *, actor=None) -> ShiftType:
    errors: dict[str, list[str]] = {}
    shift.code = (shift.code or "").strip().upper()
    shift.label = (shift.label or "").strip()
    if not shift.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    duplicate = ShiftType.objects.filter(site_id=shift.site_id, code__iexact=shift.code)
    if not shift._state.adding:
        duplicate = duplicate.exclude(pk=shift.pk)
    if shift.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur ce site.")]
    if shift.code == OFF:
        errors["code"] = [_("« OFF » est réservé aux jours de repos.")]
    if shift.paid_hours is None or shift.paid_hours <= 0:
        errors["paid_hours"] = [_("Les heures payées doivent être supérieures à zéro.")]
    if errors:
        raise ValidationError(errors)
    _stamp(shift, actor)
    shift.save()
    return shift


@transaction.atomic
def delete_shift_type(shift: ShiftType, *, actor=None) -> None:
    used = WorkCalendar.objects.filter(site_id=shift.site_id, pattern__contains=[shift.code])
    if used.exists():
        raise BusinessRuleError(
            _("Ce poste est utilisé par un calendrier de travail."), code="in_use"
        )
    shift.delete(user=actor)


@transaction.atomic
def save_calendar(calendar: WorkCalendar, *, actor=None) -> WorkCalendar:
    errors: dict[str, list[str]] = {}
    calendar.name = (calendar.name or "").strip()
    if not calendar.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    cycle = calendar.cycle_days or 0
    if not 1 <= cycle <= 56:
        errors["cycle_days"] = [_("Le cycle dure de 1 à 56 jours.")]
    pattern = calendar.pattern if isinstance(calendar.pattern, list) else None
    if pattern is None or len(pattern) != cycle:
        errors["pattern"] = [_("Indiquez un poste ou un repos pour chaque jour du cycle.")]
    else:
        pattern = [str(code).strip().upper() for code in pattern]
        codes = {
            code.upper()
            for code in ShiftType.objects.filter(site_id=calendar.site_id).values_list(
                "code", flat=True
            )
        }
        unknown = sorted({code for code in pattern if code != OFF and code not in codes})
        if unknown:
            errors["pattern"] = [
                _("Poste inconnu sur ce site : %(codes)s.") % {"codes": ", ".join(unknown)}
            ]
        calendar.pattern = pattern
    if errors:
        raise ValidationError(errors)
    _stamp(calendar, actor)
    calendar.save()
    return calendar


@transaction.atomic
def delete_calendar(calendar: WorkCalendar, *, actor=None) -> None:
    today = timezone.localdate()
    current = calendar.assignments.filter(Q(valid_to__isnull=True) | Q(valid_to__gte=today))
    if current.exists():
        raise BusinessRuleError(
            _("Ce calendrier est affecté : terminez d'abord ses affectations."), code="in_use"
        )
    calendar.delete(user=actor)


def _target_scope(assignment: CalendarAssignment) -> dict:
    if assignment.team_id is not None:
        return {"team_id": assignment.team_id}
    return {"employee_id": assignment.employee_id}


@transaction.atomic
def save_calendar_assignment(assignment: CalendarAssignment, *, actor=None) -> CalendarAssignment:
    errors: dict[str, list[str]] = {}
    if (assignment.team_id is None) == (assignment.employee_id is None):
        raise ValidationError({"team": [_("Choisissez une équipe ou une personne.")]})
    calendar = assignment.work_calendar
    if assignment.team_id is not None:
        team = assignment.team
        if team.site_id != calendar.site_id or team.deleted_at is not None:
            errors["team"] = [_("Choisissez une équipe du site du calendrier.")]
    else:
        employee = assignment.employee
        if employee.site_id != calendar.site_id or employee.status != EmployeeStatus.ACTIVE:
            errors["employee"] = [_("Choisissez une personne active du site du calendrier.")]
    if assignment.valid_to is not None and assignment.valid_to < assignment.valid_from:
        errors["valid_to"] = [_("La fin précède la date d'effet.")]
    if errors:
        raise ValidationError(errors)
    siblings = CalendarAssignment.objects.select_for_update().filter(**_target_scope(assignment))
    if not assignment._state.adding:
        siblings = siblings.exclude(pk=assignment.pk)
    start = assignment.valid_from
    end = assignment.valid_to
    previous = None
    for other in siblings:
        other_end = other.valid_to or date.max
        overlaps = other.valid_from <= (end or date.max) and start <= other_end
        if not overlaps:
            continue
        if other.valid_from < start and other.valid_to is None and assignment._state.adding:
            previous = other  # période ouverte : elle se ferme la veille
            continue
        raise ValidationError({"valid_from": [_("Une affectation couvre déjà cette période.")]})
    if previous is not None:
        previous.valid_to = start - timedelta(days=1)
        _stamp(previous, actor)
        previous.save()
    _stamp(assignment, actor)
    assignment.save()
    return assignment


@transaction.atomic
def delete_calendar_assignment(assignment: CalendarAssignment, *, actor=None) -> None:
    assignment.delete()


@transaction.atomic
def save_holiday(holiday: Holiday, *, actor=None) -> Holiday:
    errors: dict[str, list[str]] = {}
    holiday.name = (holiday.name or "").strip()
    if not holiday.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    site = holiday.site
    if site is not None:
        if site.organisation_id != holiday.organisation_id:
            errors["site"] = [_("Site inconnu.")]
        elif str(site.country) != str(holiday.country):
            errors["site"] = [_("Le site n'est pas dans ce pays.")]
    duplicate = Holiday.objects.filter(
        organisation_id=holiday.organisation_id,
        country=holiday.country,
        site_id=holiday.site_id,
        day=holiday.day,
    )
    if not holiday._state.adding:
        duplicate = duplicate.exclude(pk=holiday.pk)
    if duplicate.exists():
        errors["day"] = [_("Ce jour férié existe déjà.")]
    if errors:
        raise ValidationError(errors)
    _stamp(holiday, actor)
    holiday.save()
    return holiday


@transaction.atomic
def delete_holiday(holiday: Holiday, *, actor=None) -> None:
    holiday.delete()


@transaction.atomic
def fixed_holidays(organisation, *, country: str = "TN", year: int, actor=None) -> list[Holiday]:
    """Pré-remplit les fêtes à date fixe d'un pays pour une année (idempotent)."""
    rows = []
    for month, day, name in FIXED_HOLIDAYS.get(country, ()):
        holiday, _created = Holiday.objects.get_or_create(
            organisation=organisation,
            country=country,
            site=None,
            day=date(year, month, day),
            defaults={"name": name, "created_by": actor, "updated_by": actor},
        )
        rows.append(holiday)
    return rows
