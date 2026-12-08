"""Créneaux de travail et capacité, calculés à la lecture (lot 13.1, approche A).

Capacité d'une personne = postes de son calendrier (individuel, sinon celui de son équipe)
− jours fériés − absences + heures supplémentaires approuvées (conception 02, personnel).
Les heures sont en fuseau du site ; un poste qui passe minuit appartient au jour où il commence.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from django.db.models import Exists, OuterRef, Q, QuerySet
from django.utils import timezone

from apps.people.models import (
    OFF,
    Absence,
    CalendarAssignment,
    Employee,
    EmployeeCategory,
    EmployeeStatus,
    Holiday,
    Overtime,
    OvertimeStatus,
    ShiftType,
    WorkCalendar,
)

PERIOD_MAX_DAYS = 62
OVERTIME_CODE = "HS"
CENT = Decimal("0.01")
ON_SHIFT_CATEGORIES = (EmployeeCategory.TECHNICIAN, EmployeeCategory.SUPERVISOR)


@dataclass(frozen=True)
class Slot:
    day: date
    code: str
    starts_at: datetime
    ends_at: datetime
    hours: Decimal


def site_zone(site) -> ZoneInfo:
    return ZoneInfo(getattr(site, "timezone", "") or "Africa/Tunis")


def _days(start: date, end: date):
    day = start
    while day <= end:
        yield day
        day += timedelta(days=1)


def _hours(seconds: float) -> Decimal:
    return (Decimal(seconds) / Decimal(3600)).quantize(CENT, rounding=ROUND_HALF_UP)


def _assignments(employee: Employee, start: date, end: date) -> list[CalendarAssignment]:
    target = Q(employee_id=employee.pk)
    if employee.team_id is not None:
        target |= Q(team_id=employee.team_id)
    return list(
        CalendarAssignment.objects.filter(target, valid_from__lte=end)
        .filter(Q(valid_to__isnull=True) | Q(valid_to__gte=start))
        .filter(work_calendar__deleted_at__isnull=True)
        .select_related("work_calendar")
    )


def _pick(assignments: list[CalendarAssignment], employee: Employee, day: date):
    """Affectation individuelle couvrant `day`, sinon celle de l'équipe."""
    team_choice = None
    for assignment in assignments:
        if not assignment.covers(day):
            continue
        if assignment.employee_id == employee.pk:
            return assignment
        if team_choice is None:
            team_choice = assignment
    return team_choice


def calendar_of(employee: Employee, day: date) -> tuple[WorkCalendar, CalendarAssignment] | None:
    assignment = _pick(_assignments(employee, day, day), employee, day)
    if assignment is None:
        return None
    return assignment.work_calendar, assignment


def code_for(assignment: CalendarAssignment, day: date) -> str:
    calendar = assignment.work_calendar
    pattern = calendar.pattern or []
    if not pattern:
        return OFF
    return str(pattern[(day - assignment.cycle_start).days % len(pattern)]).upper()


def _cut(start: datetime, end: datetime, holes: list[tuple[datetime, datetime]]):
    """Morceaux de [start, end] qui ne sont couverts par aucune absence."""
    pieces = [(start, end)]
    for hole_start, hole_end in holes:
        next_pieces = []
        for piece_start, piece_end in pieces:
            if hole_end <= piece_start or hole_start >= piece_end:
                next_pieces.append((piece_start, piece_end))
                continue
            if hole_start > piece_start:
                next_pieces.append((piece_start, hole_start))
            if hole_end < piece_end:
                next_pieces.append((hole_end, piece_end))
        pieces = next_pieces
    return pieces


def shifts(employee: Employee, start: date, end: date) -> list[Slot]:
    """Créneaux de travail de `employee` du `start` au `end` inclus (heures payées)."""
    if employee.status != EmployeeStatus.ACTIVE or employee.deleted_at is not None:
        return []
    site = employee.site
    zone = site_zone(site)
    assignments = _assignments(employee, start, end)
    window_start = datetime.combine(start, datetime.min.time(), tzinfo=zone)
    window_end = datetime.combine(end + timedelta(days=2), datetime.min.time(), tzinfo=zone)
    absences = [
        (row.starts_at, row.ends_at)
        for row in Absence.objects.filter(
            employee_id=employee.pk, starts_at__lt=window_end, ends_at__gt=window_start
        ).order_by("starts_at")
    ]
    slots: list[Slot] = []
    if assignments:
        site_ids = {assignment.work_calendar.site_id for assignment in assignments}
        types = {
            (shift.site_id, shift.code.upper()): shift
            for shift in ShiftType.objects.filter(site_id__in=site_ids)
        }
        holidays = set(
            Holiday.objects.filter(
                organisation_id=employee.organisation_id,
                country=site.country,
                day__range=(start, end),
            )
            .filter(Q(site__isnull=True) | Q(site_id=site.pk))
            .values_list("day", flat=True)
        )
        for day in _days(start, end):
            if day in holidays:
                continue
            assignment = _pick(assignments, employee, day)
            if assignment is None:
                continue
            code = code_for(assignment, day)
            shift = types.get((assignment.work_calendar.site_id, code))
            if code == OFF or shift is None:
                continue
            starts_at = datetime.combine(day, shift.start_time, tzinfo=zone)
            end_day = day + timedelta(days=1) if shift.crosses_midnight else day
            ends_at = datetime.combine(end_day, shift.end_time, tzinfo=zone)
            length = (ends_at - starts_at).total_seconds()
            for piece_start, piece_end in _cut(starts_at, ends_at, absences):
                share = Decimal((piece_end - piece_start).total_seconds()) / Decimal(length)
                hours = (shift.paid_hours * share).quantize(CENT, rounding=ROUND_HALF_UP)
                slots.append(Slot(day, shift.code, piece_start, piece_end, hours))
    overtime = Overtime.objects.filter(
        employee_id=employee.pk,
        status=OvertimeStatus.APPROVED,
        starts_at__gte=window_start,
        starts_at__lt=datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=zone),
    )
    for row in overtime:
        hours = _hours((row.ends_at - row.starts_at).total_seconds())
        slots.append(
            Slot(
                row.starts_at.astimezone(zone).date(),
                OVERTIME_CODE,
                row.starts_at,
                row.ends_at,
                hours,
            )
        )
    slots.sort(key=lambda slot: slot.starts_at)
    return slots


def _by_day(slots: list[Slot], start: date, end: date) -> list[dict]:
    hours = {day: Decimal("0.00") for day in _days(start, end)}
    for slot in slots:
        if slot.day in hours:
            hours[slot.day] += slot.hours
    return [{"day": day, "hours": value} for day, value in hours.items()]


def capacity(employee: Employee, start: date, end: date, *, slots: list[Slot] | None = None):
    slots = shifts(employee, start, end) if slots is None else slots
    days = _by_day(slots, start, end)
    return {
        "has_calendar": bool(_assignments(employee, start, end)),
        "days": days,
        "total": sum((row["hours"] for row in days), Decimal("0.00")),
    }


def team_capacity(team, start: date, end: date) -> dict:
    members = Employee.objects.filter(team_id=team.pk, status=EmployeeStatus.ACTIVE).select_related(
        "site"
    )
    totals = {day: Decimal("0.00") for day in _days(start, end)}
    rows = []
    for member in members:
        result = capacity(member, start, end)
        for row in result["days"]:
            totals[row["day"]] += row["hours"]
        rows.append({"employee": member, "total": result["total"]})
    return {
        "members": rows,
        "days": [{"day": day, "hours": value} for day, value in totals.items()],
        "total": sum(totals.values(), Decimal("0.00")),
    }


def on_shift(site, at: datetime) -> list[Employee]:
    """Personnes de la maintenance (techniciens, agents de maîtrise) en poste à `at`."""
    day = at.astimezone(site_zone(site)).date()
    present = []
    candidates = Employee.objects.filter(
        site_id=site.pk, status=EmployeeStatus.ACTIVE, category__in=ON_SHIFT_CATEGORIES
    ).select_related("site")
    for employee in candidates:
        slots = shifts(employee, day - timedelta(days=1), day)
        if any(slot.starts_at <= at < slot.ends_at for slot in slots):
            present.append(employee)
    return present


def is_absent(employee: Employee, at: datetime | None = None) -> bool:
    moment = at or timezone.now()
    return Absence.objects.filter(
        employee_id=employee.pk, starts_at__lte=moment, ends_at__gt=moment
    ).exists()


def absent_now(queryset: QuerySet) -> QuerySet:
    now = timezone.now()
    return queryset.annotate(
        is_absent=Exists(
            Absence.objects.filter(employee_id=OuterRef("pk"), starts_at__lte=now, ends_at__gt=now)
        )
    )
