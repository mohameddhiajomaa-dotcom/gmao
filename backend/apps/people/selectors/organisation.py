"""Organisation d'une personne pour sa fiche (bloc 2.2) : rattachement, équipe, hiérarchie,
métier et poste du jour. Aucune donnée sensible. Les personnes citées portent `readable` : on
affiche le nom, le lien vers la fiche seulement si le lecteur peut l'ouvrir."""

from datetime import datetime, time, timedelta

from django.utils import timezone

from apps.people.api.access import visible_employees
from apps.people.models import Absence, Employee, EmployeeStatus, ShiftType
from apps.people.services import availability


def _person(employee: Employee | None, readable: set) -> dict | None:
    if employee is None:
        return None
    return {
        "id": employee.pk,
        "full_name": employee.full_name,
        "employee_number": employee.employee_number,
        "readable": employee.pk in readable,
    }


def _today(employee: Employee) -> tuple[dict | None, dict]:
    zone = availability.site_zone(employee.site)
    day = timezone.localtime(timezone.now(), zone).date()
    start = datetime.combine(day, time.min, tzinfo=zone)
    absence = (
        Absence.objects.filter(
            employee_id=employee.pk, starts_at__lt=start + timedelta(days=1), ends_at__gt=start
        )
        .order_by("starts_at")
        .first()
    )
    found = availability.calendar_of(employee, day)
    calendar = None
    today = {"kind": "OFF", "shift_code": None, "start": None, "end": None, "absence_kind": None}
    if found is not None:
        work_calendar, assignment = found
        calendar = {"id": work_calendar.pk, "name": work_calendar.name}
        code = availability.code_for(assignment, day)
        shift = (
            ShiftType.objects.filter(site_id=employee.site_id, code=code).first()
            if code != availability.OFF
            else None
        )
        if shift is not None:
            today.update(
                kind="SHIFT", shift_code=shift.code, start=shift.start_time, end=shift.end_time
            )
    if absence is not None:
        today.update(kind="ABSENT", absence_kind=absence.absence_type)
    return calendar, today


def organisation_of(employee: Employee, viewer) -> dict:
    readable = set(visible_employees(viewer).values_list("pk", flat=True))
    active = Employee.objects.filter(status=EmployeeStatus.ACTIVE).order_by(
        "last_name", "first_name"
    )
    department = employee.department
    team = employee.team
    calendar, today = _today(employee)
    return {
        "site": {"id": employee.site_id, "code": employee.site.code, "name": employee.site.name},
        "department": None
        if department is None
        else {
            "id": department.pk,
            "name": department.name,
            "head": _person(department.head, readable),
        },
        "team": None
        if team is None
        else {
            "id": team.pk,
            "name": team.name,
            "leader": _person(team.leader, readable),
            "members": [_person(row, readable) for row in active.filter(team=team)],
        },
        "manager": _person(employee.manager, readable),
        "reports": [_person(row, readable) for row in active.filter(manager=employee)],
        "job_title": employee.job_title.name if employee.job_title_id else None,
        "category": employee.category,
        "trades": [
            {"name": row.trade.name, "is_primary": row.is_primary}
            for row in employee.trades.select_related("trade")
        ],
        "calendar": calendar,
        "today": today,
    }
