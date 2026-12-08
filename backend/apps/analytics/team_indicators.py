"""Indicateurs d'équipe et individuels (lot 24.2, SPEC 9.10, E79).

Sur une période (dates incluses, fuseau du site) :
- taux d'occupation = heures pointées sur OT / heures de poste (calendriers, hors heures
  supplémentaires) ;
- part préventif / correctif des heures pointées, selon 02 § 18 (lot 25.1 : préventif ÷
  (préventif + correctif), fonction partagée `advanced.preventive_split`) ;
- temps réel / temps prévu sur les OT clos de la période : pour une équipe, ses OT (temps estimé) ;
  pour une personne, les OT où elle était affectée (heures prévues de ses affectations).

Les indicateurs individuels servent l'organisation et la formation, pas la surveillance : ils ne
classent pas les personnes (SPEC 9.10)."""

from datetime import date, datetime, time, timedelta
from decimal import Decimal

from django.db.models import Sum

from apps.analytics.services.advanced import preventive_split
from apps.people.models import Employee, EmployeeStatus, Team
from apps.people.services.availability import OVERTIME_CODE, shifts, site_zone
from apps.work.models import BaseState, TimeEntry, WorkOrder, WorkOrderAssignment

ZERO = Decimal("0.00")
CENT = Decimal("0.01")
MILLI = Decimal("0.001")


def _ratio(part: Decimal, whole: Decimal) -> Decimal | None:
    return (part / whole).quantize(MILLI) if whole else None


def _window(site, start: date, end: date) -> tuple[datetime, datetime]:
    zone = site_zone(site)
    return (
        datetime.combine(start, time.min, tzinfo=zone),
        datetime.combine(end + timedelta(days=1), time.min, tzinfo=zone),
    )


def _capacity(people, start: date, end: date) -> Decimal:
    return sum(
        (
            slot.hours
            for person in people
            for slot in shifts(person, start, end)
            if slot.code != OVERTIME_CODE
        ),
        ZERO,
    )


def _split(entries) -> dict:
    """Heures pointées et part du préventif / correctif (fonction partagée de 02 § 18 : les autres
    types d'OT ne comptent pas dans les parts)."""
    total = entries.aggregate(value=Sum("hours"))["value"] or ZERO
    split = preventive_split(entries)
    return {
        "wo_hours": total.quantize(CENT),
        "preventive_hours": split["preventive_hours"],
        "corrective_hours": split["corrective_hours"],
        "preventive_share": split["preventive_share"],
        "corrective_share": split["corrective_share"],
    }


def _measures(people, entries, planned: Decimal, actual: Decimal, start, end) -> dict:
    capacity = _capacity(people, start, end).quantize(CENT)
    split = _split(entries)
    return {
        "capacity_hours": capacity,
        **split,
        "occupancy": _ratio(split["wo_hours"], capacity),
        "planned_hours": planned.quantize(CENT),
        "actual_hours": actual.quantize(CENT),
        "actual_vs_planned": _ratio(actual, planned),
    }


def _closed(site, start, end):
    window_start, window_end = _window(site, start, end)
    return WorkOrder.objects.filter(
        base_state=BaseState.CLOSED, actual_end__gte=window_start, actual_end__lt=window_end
    )


def team_measures(team: Team, start: date, end: date) -> dict:
    people = list(
        Employee.objects.filter(team_id=team.pk, status=EmployeeStatus.ACTIVE).select_related(
            "site"
        )
    )
    window_start, window_end = _window(team.site, start, end)
    entries = TimeEntry.objects.filter(
        employee__in=people,
        ended_at__isnull=False,
        started_at__gte=window_start,
        started_at__lt=window_end,
    )
    orders = _closed(team.site, start, end).filter(team=team, estimated_hours__gt=0)
    planned = orders.aggregate(value=Sum("estimated_hours"))["value"] or ZERO
    actual = (
        TimeEntry.objects.filter(work_order__in=orders, ended_at__isnull=False).aggregate(
            value=Sum("hours")
        )["value"]
        or ZERO
    )
    return {"members": len(people), **_measures(people, entries, planned, actual, start, end)}


def team_indicators(user, *, site_id, start: date, end: date, teams=None) -> list[dict]:
    """Une ligne par équipe du site (ou des équipes données), dans l'ordre des noms."""
    rows = teams if teams is not None else Team.objects.filter(site_id=site_id)
    return [
        {"team": team.pk, "code": team.code, "name": team.name, **team_measures(team, start, end)}
        for team in rows.select_related("site").order_by("name")
    ]


def individual_indicators(employee: Employee, *, start: date, end: date) -> dict:
    window_start, window_end = _window(employee.site, start, end)
    entries = TimeEntry.objects.filter(
        employee=employee,
        ended_at__isnull=False,
        started_at__gte=window_start,
        started_at__lt=window_end,
    )
    assignments = WorkOrderAssignment.objects.filter(
        employee=employee, work_order__in=_closed(employee.site, start, end)
    )
    planned = assignments.aggregate(value=Sum("planned_hours"))["value"] or ZERO
    actual = (
        TimeEntry.objects.filter(
            employee=employee,
            ended_at__isnull=False,
            work_order__in=assignments.values("work_order"),
        ).aggregate(value=Sum("hours"))["value"]
        or ZERO
    )
    return _measures([employee], entries, planned, actual, start, end)
