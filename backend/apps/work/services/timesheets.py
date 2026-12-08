"""Feuilles de temps (lot 24.2, SPEC 9.10, E79).

Semaine du lundi au dimanche dans le fuseau du site de la personne. Les heures d'OT viennent des
pointages (`TimeEntry`) ; la feuille ajoute des lignes hors OT. Brouillon → soumise (à partir du
vendredi, aucun chronomètre en cours) → validée ou refusée (motif) ; le responsable rouvre une
feuille validée. Soumise ou validée, la semaine est verrouillée (`check_unlocked`).

Droits : la personne remplit et soumet la sienne (`fill_own_timesheet`) ; le chef de son équipe
(`validate_team_timesheet`) ou le responsable du site (`validate_timesheet`) décident ; personne
ne décide de sa propre feuille. Aucun coût n'est exposé ici."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_perm_somewhere, has_site_perm
from apps.people.models import Employee, Team
from apps.people.services.availability import OVERTIME_CODE, shifts, site_zone
from apps.work.models import (
    TimeEntry,
    Timesheet,
    TimesheetLine,
    TimesheetLineKind,
    TimesheetStatus,
)

VIEW = "work.view_timesheet"
VIEW_TEAM = "work.view_team_timesheet"
FILL = "work.fill_own_timesheet"
VALIDATE = "work.validate_timesheet"
VALIDATE_TEAM = "work.validate_team_timesheet"
LOCKING = (TimesheetStatus.SUBMITTED, TimesheetStatus.VALIDATED)
ZERO = Decimal("0.00")
CENT = Decimal("0.01")


def _denied():
    return PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


def _leads(user, employee: Employee) -> bool:
    return bool(
        employee.team_id and Team.objects.filter(pk=employee.team_id, leader__user=user).exists()
    )


def is_own(user, employee: Employee) -> bool:
    return employee.user_id is not None and employee.user_id == user.pk


def can_fill(user, employee: Employee) -> bool:
    return is_own(user, employee) and has_perm_somewhere(user, FILL)


def can_read(user, employee: Employee) -> bool:
    return (
        has_site_perm(user, VIEW, employee.site_id)
        or (has_perm_somewhere(user, VIEW_TEAM) and _leads(user, employee))
        or can_fill(user, employee)
    )


def can_validate(user, employee: Employee) -> bool:
    if is_own(user, employee):
        return False
    return has_site_perm(user, VALIDATE, employee.site_id) or (
        has_perm_somewhere(user, VALIDATE_TEAM) and _leads(user, employee)
    )


def week_start_of(employee: Employee, day: date) -> date:
    return day - timedelta(days=day.weekday())


def week_of_moment(employee: Employee, moment: datetime) -> date:
    return week_start_of(employee, moment.astimezone(site_zone(employee.site)).date())


def current_week(employee: Employee) -> date:
    return week_of_moment(employee, timezone.now())


def _window(employee: Employee, week_start: date) -> tuple[datetime, datetime]:
    start = datetime.combine(week_start, time.min, tzinfo=site_zone(employee.site))
    return start, start + timedelta(days=7)


def _check_week(week_start: date) -> None:
    if week_start.weekday() != 0:
        raise ValidationError({"week": [_("Une semaine commence un lundi.")]})


def sheet_for(employee: Employee, week_start: date, *, create: bool = False) -> Timesheet | None:
    _check_week(week_start)
    sheet = Timesheet.objects.filter(employee=employee, week_start=week_start).first()
    if sheet is None and create:
        sheet = Timesheet.objects.create(employee=employee, week_start=week_start)
    return sheet


def week(employee: Employee, week_start: date) -> dict:
    """Semaine calculée : par jour, pointages par OT, lignes hors OT, total, poste, dépassement."""
    _check_week(week_start)
    start, end = _window(employee, week_start)
    tz = site_zone(employee.site)
    days = [week_start + timedelta(days=offset) for offset in range(7)]
    entries = (
        TimeEntry.objects.filter(
            employee=employee, started_at__gte=start, started_at__lt=end, ended_at__isnull=False
        )
        .select_related("work_order")
        .order_by("started_at")
    )
    running = TimeEntry.objects.filter(employee=employee, ended_at__isnull=True).exists()
    sheet = Timesheet.objects.filter(employee=employee, week_start=week_start).first()
    lines = list(sheet.lines.all()) if sheet else []
    slots = shifts(employee, week_start, days[-1])
    has_calendar = any(slot.code != OVERTIME_CODE for slot in slots)
    planned: dict[date, Decimal] = {}
    approved = ZERO
    for slot in slots:
        if slot.code == OVERTIME_CODE:
            approved += slot.hours
        else:
            planned[slot.day] = planned.get(slot.day, ZERO) + slot.hours
    by_day: dict[date, dict] = {day: {} for day in days}
    for row in entries:
        day = row.started_at.astimezone(tz).date()
        bucket = by_day[day].setdefault(
            row.work_order_id,
            {
                "work_order": row.work_order_id,
                "code": row.work_order.code,
                "title": row.work_order.title,
                "hours": ZERO,
            },
        )
        bucket["hours"] += row.hours or ZERO
    result_days = []
    for day in days:
        wo_rows = list(by_day[day].values())
        other = [
            {"id": line.pk, "kind": line.kind, "hours": line.hours, "comment": line.comment}
            for line in lines
            if line.day == day
        ]
        total = sum((row["hours"] for row in wo_rows), ZERO) + sum(
            (row["hours"] for row in other), ZERO
        )
        cap = planned.get(day, ZERO)
        excess = max(total - cap, ZERO) if has_calendar else ZERO
        result_days.append(
            {
                "day": day,
                "entries": wo_rows,
                "other": other,
                "total": total.quantize(CENT),
                "capacity": cap,
                "excess": excess.quantize(CENT),
            }
        )
    wo_hours = sum((sum((r["hours"] for r in d["entries"]), ZERO) for d in result_days), ZERO)
    other_hours = sum((sum((r["hours"] for r in d["other"]), ZERO) for d in result_days), ZERO)
    excess = sum((d["excess"] for d in result_days), ZERO)
    return {
        "week_start": week_start,
        "days": result_days,
        "wo_hours": wo_hours.quantize(CENT),
        "other_hours": other_hours.quantize(CENT),
        "total": (wo_hours + other_hours).quantize(CENT),
        "capacity": sum(planned.values(), ZERO).quantize(CENT),
        "has_calendar": has_calendar,
        "excess": excess.quantize(CENT),
        "approved_overtime": approved.quantize(CENT),
        "uncovered": max(excess - approved, ZERO).quantize(CENT),
        "running_timer": running,
    }


def _editable(sheet: Timesheet) -> None:
    if sheet.status in LOCKING:
        raise BusinessRuleError(
            _("La feuille est soumise ou validée : elle ne se modifie plus."),
            code="timesheet_locked",
        )


@transaction.atomic
def save_line(
    sheet: Timesheet, *, actor=None, day: date, kind: str, hours, comment: str = ""
) -> TimesheetLine:
    if actor is not None and not can_fill(actor, sheet.employee):
        raise _denied()
    _editable(sheet)
    errors: dict[str, list[str]] = {}
    if not sheet.week_start <= day <= sheet.week_start + timedelta(days=6):
        errors["day"] = [_("Ce jour n'est pas dans la semaine de la feuille.")]
    if kind not in TimesheetLineKind.values:
        errors["kind"] = [_("Nature inconnue.")]
    hours = Decimal(str(hours)) if hours is not None else None
    if hours is None or hours <= 0 or hours > 24:
        errors["hours"] = [_("Entre 0 et 24 heures.")]
    if errors:
        raise ValidationError(errors)
    line = TimesheetLine(
        timesheet=sheet, day=day, kind=kind, hours=hours, comment=(comment or "").strip()
    )
    if actor is not None:
        line.created_by = line.updated_by = actor
    line.save()
    return line


@transaction.atomic
def delete_line(line: TimesheetLine, *, actor=None) -> None:
    if actor is not None and not can_fill(actor, line.timesheet.employee):
        raise _denied()
    _editable(line.timesheet)
    line.delete()


def _decide(sheet: Timesheet, actor, status: str, comment: str = "") -> Timesheet:
    if actor is not None and not can_validate(actor, sheet.employee):
        raise _denied()
    if sheet.status != TimesheetStatus.SUBMITTED:
        raise BusinessRuleError(_("Seule une feuille soumise se décide."), code="timesheet_status")
    sheet.status = status
    sheet.validated_by = actor
    sheet.validated_at = timezone.now()
    sheet.comment = comment
    sheet.updated_by = actor
    sheet.save()
    return sheet


@transaction.atomic
def submit(sheet: Timesheet, *, actor=None, today: date | None = None) -> Timesheet:
    if actor is not None and not can_fill(actor, sheet.employee):
        raise _denied()
    _editable(sheet)
    employee = sheet.employee
    today = today or timezone.now().astimezone(site_zone(employee.site)).date()
    if today < sheet.week_start + timedelta(days=4):
        raise BusinessRuleError(
            _("Une feuille se soumet à partir du vendredi de sa semaine."), code="too_early"
        )
    if TimeEntry.objects.filter(employee=employee, ended_at__isnull=True).exists():
        raise BusinessRuleError(_("Arrêtez d'abord le chronomètre en cours."), code="timer_running")
    summary = week(employee, sheet.week_start)
    sheet.total_hours = summary["total"]
    sheet.overtime_hours = summary["excess"]
    sheet.status = TimesheetStatus.SUBMITTED
    sheet.submitted_at = timezone.now()
    sheet.validated_by = None
    sheet.validated_at = None
    sheet.comment = ""
    if actor is not None:
        sheet.updated_by = actor
    sheet.save()
    return sheet


@transaction.atomic
def validate(sheet: Timesheet, *, actor=None) -> Timesheet:
    return _decide(sheet, actor, TimesheetStatus.VALIDATED)


@transaction.atomic
def reject(sheet: Timesheet, *, actor=None, comment: str) -> Timesheet:
    comment = (comment or "").strip()
    if not comment:
        raise ValidationError({"comment": [_("Indiquez le motif du refus.")]})
    return _decide(sheet, actor, TimesheetStatus.REJECTED, comment)


@transaction.atomic
def reopen(sheet: Timesheet, *, actor=None) -> Timesheet:
    """Le responsable remet une feuille validée en brouillon (correction après coup)."""
    if actor is not None and not has_site_perm(actor, VALIDATE, sheet.employee.site_id):
        raise _denied()
    if sheet.status != TimesheetStatus.VALIDATED:
        raise BusinessRuleError(_("Seule une feuille validée se rouvre."), code="timesheet_status")
    sheet.status = TimesheetStatus.DRAFT
    sheet.total_hours = sheet.overtime_hours = None
    sheet.submitted_at = sheet.validated_at = None
    sheet.validated_by = None
    if actor is not None:
        sheet.updated_by = actor
    sheet.save()
    return sheet


def locked(employee: Employee, moment: datetime) -> bool:
    return Timesheet.objects.filter(
        employee=employee, week_start=week_of_moment(employee, moment), status__in=LOCKING
    ).exists()


def check_unlocked(employee: Employee, *moments) -> None:
    """Refuse un pointage dont la semaine est soumise ou validée (`week_locked`)."""
    for moment in moments:
        if moment is not None and locked(employee, moment):
            raise BusinessRuleError(
                _("La semaine du %(day)s est soumise ou validée : ses pointages sont verrouillés.")
                % {"day": f"{week_of_moment(employee, moment):%d/%m/%Y}"},
                code="week_locked",
            )
