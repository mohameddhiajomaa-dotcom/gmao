"""Calendriers, jours fériés, absences et heures supplémentaires de démonstration (lot 13.1).

Sfax : maintenance en 2×8 (EQ-MEC et EQ-ELA en rotation hebdomadaire), deux techniciens d'EQ-ELA
en 3×8 pour couvrir la nuit, encadrement, magasin et sous-traitant en journée. Sousse : EQ-SOU,
magasin et sous-traitant en journée.
Fériés tunisiens 2025 à 2027 (fêtes religieuses : dates officielles ou annoncées). Une douzaine
d'absences passées et une absence à venir qui touche un OT planifié (règle 15). Quatre heures
supplémentaires approuvées, deux en attente. Astreinte hebdomadaire tournante sur chaque site
(lot 13.2). Idempotent (calendriers et astreintes gardés séparément) ; aucun e-mail."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db import transaction
from django.utils import timezone

from apps.core.models import Organisation, Site, User
from apps.core.services.notifications import suppressed
from apps.people.models import (
    Absence,
    CalendarAssignment,
    Employee,
    EmployeeStatus,
    Holiday,
    OnCallShift,
    Overtime,
    ShiftType,
    Team,
    Trade,
    WorkCalendar,
)
from apps.people.services import absences, calendars, oncall

SHIFTS = (
    ("J", "Journée", time(8), time(16)),
    ("M", "Matin", time(5), time(13)),
    ("AM", "Après-midi", time(13), time(21)),
    ("N", "Nuit", time(21), time(5)),
)
DAY = ["J"] * 5 + ["OFF"] * 2
TWO_SHIFTS = ["M"] * 5 + ["OFF"] * 2 + ["AM"] * 5 + ["OFF"] * 2
THREE_SHIFTS = ["M"] * 5 + ["OFF"] * 2 + ["AM"] * 5 + ["OFF"] * 2 + ["N"] * 5 + ["OFF"] * 2

# Fêtes religieuses chômées en Tunisie (une ligne par jour) ; 2027 : dates annoncées.
RELIGIOUS = (
    (date(2025, 3, 30), "Aïd el-Fitr"),
    (date(2025, 3, 31), "Aïd el-Fitr"),
    (date(2025, 6, 6), "Aïd el-Idha"),
    (date(2025, 6, 7), "Aïd el-Idha"),
    (date(2025, 6, 26), "Ras el-Am el-Hijri"),
    (date(2025, 9, 4), "Mouled"),
    (date(2026, 3, 20), "Aïd el-Fitr"),
    (date(2026, 3, 21), "Aïd el-Fitr"),
    (date(2026, 5, 27), "Aïd el-Idha"),
    (date(2026, 5, 28), "Aïd el-Idha"),
    (date(2026, 6, 16), "Ras el-Am el-Hijri"),
    (date(2026, 8, 25), "Mouled"),
    (date(2027, 3, 9), "Aïd el-Fitr"),
    (date(2027, 3, 10), "Aïd el-Fitr"),
    (date(2027, 5, 16), "Aïd el-Idha"),
    (date(2027, 5, 17), "Aïd el-Idha"),
    (date(2027, 6, 6), "Ras el-Am el-Hijri"),
    (date(2027, 8, 14), "Mouled"),
)

# (matricule, il y a N jours, durée en jours, type) : absences passées, sans chevauchement.
PAST_ABSENCES = (
    ("M0006", 420, 10, "LEAVE"),
    ("M0007", 380, 2, "TRAINING"),
    ("M0008", 330, 5, "LEAVE"),
    ("M0011", 300, 3, "TRAINING"),
    ("M0012", 260, 12, "LEAVE"),
    ("M0016", 220, 1, "ABSENCE"),
    ("M0017", 180, 5, "LEAVE"),
    ("M0009", 150, 2, "TRAINING"),
    ("M0013", 120, 7, "LEAVE"),
    ("M0018", 75, 4, "LEAVE"),
    ("M0010", 40, 1, "OTHER"),
    ("M0020", 20, 3, "TRAINING"),
)
# (matricule, il y a N jours, début, fin, approuvées)
OVERTIME = (
    ("M0007", 200, 13, 17, True),
    ("M0008", 120, 16, 20, True),
    ("M0011", 60, 21, 23, True),
    ("M0016", 30, 8, 12, True),
    ("M0009", 6, 13, 17, False),
    ("M0013", 3, 21, 23, False),
)
UPCOMING_EMPLOYEE = "M0006"
# Astreinte hebdomadaire (lot 13.2) : chefs d'équipe et techniciens confirmés de chaque site.
ON_CALL_ROTATION = {
    "SFX": ("M0003", "M0008", "M0004", "M0012", "M0015"),
    "SOU": ("M0005", "M0018", "M0016"),
}


def _summary(org) -> str:
    counts = (
        WorkCalendar.objects.filter(site__organisation=org).count(),
        CalendarAssignment.objects.filter(work_calendar__site__organisation=org).count(),
        Holiday.objects.filter(organisation=org).count(),
        Absence.objects.filter(employee__organisation=org).count(),
        Overtime.objects.filter(employee__organisation=org).count(),
        OnCallShift.objects.filter(site__organisation=org).count(),
    )
    return (
        "calendriers : {} calendriers, {} affectations, {} fériés, {} absences, "
        "{} heures supplémentaires, {} astreintes".format(*counts)
    )


def _monday_before(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _shifts(site) -> None:
    for code, label, start, end in SHIFTS:
        calendars.save_shift_type(
            ShiftType(
                site=site,
                code=code,
                label=label,
                start_time=start,
                end_time=end,
                paid_hours=Decimal(8),
            )
        )


def _calendar(site, name, regime, pattern) -> WorkCalendar:
    return calendars.save_calendar(
        WorkCalendar(site=site, name=name, regime=regime, cycle_days=len(pattern), pattern=pattern)
    )


def _assign(calendar, start, *, cycle_start, team=None, employee=None) -> None:
    calendars.save_calendar_assignment(
        CalendarAssignment(
            work_calendar=calendar,
            team=team,
            employee=employee,
            cycle_start=cycle_start,
            valid_from=start,
        )
    )


def _people(org, numbers) -> dict[str, Employee]:
    return {
        person.employee_number: person
        for person in Employee.objects.filter(organisation=org, employee_number__in=numbers)
    }


def _at(day: date, hour: int) -> datetime:
    return datetime.combine(day, time(hour), tzinfo=ZoneInfo("Africa/Tunis"))


def _upcoming_absence(org, manager, today) -> None:
    """Absence à venir d'un technicien sur un créneau d'OT planifié (règle 15 visible)."""
    from apps.work.models import BaseState, WorkOrder, WorkOrderAssignment
    from apps.work.services import labor

    person = Employee.objects.filter(organisation=org, employee_number=UPCOMING_EMPLOYEE).first()
    if person is None:
        return
    day = today + timedelta(days=10)
    while day.weekday() >= 5:
        day += timedelta(days=1)
    open_states = (BaseState.APPROVED, BaseState.PLANNED, BaseState.WAITING_PARTS)
    assignment = (
        WorkOrderAssignment.objects.filter(employee=person, work_order__base_state__in=open_states)
        .select_related("work_order")
        .order_by("work_order__code")
        .first()
    )
    if assignment is None:
        work_order = (
            WorkOrder.objects.filter(
                organisation=org, site_id=person.site_id, base_state__in=open_states
            )
            .order_by("code")
            .first()
        )
        trade = Trade.objects.filter(organisation=org, code="MEC").first()
        if work_order is None or trade is None:
            return
        assignment = WorkOrderAssignment(
            work_order=work_order, trade=trade, employee=person, planned_hours=Decimal(4)
        )
    assignment.scheduled_start = _at(day, 8)
    assignment.scheduled_end = _at(day, 12)
    labor.save_assignment(assignment, user=manager)
    absences.save_absence(
        Absence(
            employee=person,
            starts_at=_at(day - timedelta(days=1), 0),
            ends_at=_at(day + timedelta(days=2), 0),
            absence_type="LEAVE",
            comment="Congé annuel",
        )
    )


def _calendars(org: Organisation, today: date, start: date) -> None:
    sites = {site.code: site for site in Site.objects.filter(organisation=org)}
    teams = {team.code: team for team in Team.objects.filter(site__organisation=org)}
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    with suppressed():
        for site in sites.values():
            _shifts(site)
        sfx, sou = sites.get("SFX"), sites.get("SOU")
        if sfx is not None:
            rotation = _calendar(sfx, "Maintenance 2×8", "TWO_SHIFTS", TWO_SHIFTS)
            for offset, code in ((0, "EQ-MEC"), (7, "EQ-ELA")):
                if code in teams:
                    _assign(
                        rotation,
                        start,
                        cycle_start=start + timedelta(days=offset),
                        team=teams[code],
                    )
            nights = _calendar(sfx, "Couverture 3×8", "THREE_SHIFTS", THREE_SHIFTS)
            people = _people(org, ("M0012", "M0013"))
            for offset, number in ((14, "M0012"), (7, "M0013")):
                if number in people:
                    _assign(
                        nights,
                        start,
                        cycle_start=start + timedelta(days=offset),
                        employee=people[number],
                    )
            office = _calendar(sfx, "Journée Sfax", "DAY", DAY)
            for person in _people(org, ("M0001", "M0002", "M0021", "M0022", "M0024")).values():
                _assign(office, start, cycle_start=start, employee=person)
        if sou is not None:
            day_sou = _calendar(sou, "Journée Sousse", "DAY", DAY)
            if "EQ-SOU" in teams:
                _assign(day_sou, start, cycle_start=start, team=teams["EQ-SOU"])
            for person in _people(org, ("M0023", "M0025")).values():
                _assign(day_sou, start, cycle_start=start, employee=person)

        for year in (2025, 2026, 2027):
            calendars.fixed_holidays(org, country="TN", year=year)
        for day, name in RELIGIOUS:
            Holiday.objects.get_or_create(
                organisation=org, country="TN", site=None, day=day, defaults={"name": name}
            )

        numbers = {row[0] for row in PAST_ABSENCES} | {row[0] for row in OVERTIME}
        people = _people(org, numbers)
        for number, ago, length, kind in PAST_ABSENCES:
            if number not in people:
                continue
            first = today - timedelta(days=ago)
            absences.save_absence(
                Absence(
                    employee=people[number],
                    starts_at=_at(first, 0),
                    ends_at=_at(first + timedelta(days=length), 0),
                    absence_type=kind,
                )
            )
        for number, ago, begin, end, approved in OVERTIME:
            if number not in people:
                continue
            day = today - timedelta(days=ago)
            row = absences.save_overtime(
                Overtime(
                    employee=people[number],
                    starts_at=_at(day, begin),
                    ends_at=_at(day, end),
                    reason="Arrêt de ligne : remise en service",
                )
            )
            if approved:
                absences.decide_overtime(row, actor=manager, approve=True)
        if manager is not None:
            _upcoming_absence(org, manager, today)


def _on_call(org: Organisation, today: date, start: date) -> None:
    """Astreinte hebdomadaire tournante sur chaque site (lot 13.2), du début des calendriers à
    trois mois devant."""
    turns = (today + timedelta(days=91) - start).days // 7 + 1
    for code, numbers in ON_CALL_ROTATION.items():
        site = Site.objects.filter(organisation=org, code=code).first()
        if site is None:
            continue
        people = _people(org, numbers)
        crew = [
            people[number]
            for number in numbers
            if number in people
            and people[number].site_id == site.pk
            and people[number].status == EmployeeStatus.ACTIVE
        ]
        if crew:
            oncall.generate(site, employees=crew, start=start, days=7, turns=turns)


@transaction.atomic
def seed_calendars(org: Organisation) -> str:
    today = timezone.localdate()
    start = _monday_before(today - timedelta(days=548))
    with suppressed():
        if not WorkCalendar.all_objects.filter(site__organisation=org).exists():
            _calendars(org, today, start)
        if not OnCallShift.objects.filter(site__organisation=org).exists():
            _on_call(org, today, start)
    return _summary(org)
