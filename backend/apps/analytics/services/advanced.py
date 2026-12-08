"""KPI avancés de SPEC 14 encore absents (lot 25.1, E80), selon 02 § 18.

- Part du préventif = heures préventives ÷ (préventives + correctives) ; les autres types d'OT
  (amélioratif, sécurité, réparation) ne comptent pas. Partagée avec les indicateurs d'équipe.
- Taux de réalisation des PM = OT préventifs réalisés dans la tolérance ÷ OT préventifs échus ;
  tolérance : 10 % de la périodicité calendaire, et au moins la semaine d'échéance (bloc 6.2).
- Backlog en semaines = heures restantes des OT approuvés non terminés ÷ capacité hebdomadaire
  (calendriers, quatre prochaines semaines).
- Ponctualité des fournisseurs : mesure du lot 10.2 (première date promise), 12 mois."""

import math
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Sum
from django.utils import timezone

from apps.analytics.services.scope import Scope, work_orders
from apps.people.models import Employee, EmployeeStatus, EmployeeTrade
from apps.people.services import availability
from apps.work.models import BaseState, TimeEntry, WorkOrder

PREVENTIVE = ("PREVENTIVE_TIME", "PREVENTIVE_CONDITION", "PREDICTIVE", "REGULATORY")
CORRECTIVE = ("CORRECTIVE",)
PM_TOLERANCE = Decimal("0.10")
UNIT_DAYS = {"DAY": 1, "WEEK": 7, "MONTH": 30, "YEAR": 365}
BACKLOG_STATES = (
    BaseState.APPROVED,
    BaseState.PLANNED,
    BaseState.WAITING_PARTS,
    BaseState.IN_PROGRESS,
)
CAPACITY_WEEKS = 4
ZERO = Decimal("0.00")
CENT = Decimal("0.01")
MILLI = Decimal("0.001")


def ratio(part, whole) -> Decimal | None:
    return (Decimal(part) / Decimal(whole)).quantize(MILLI) if whole else None


def _hours(entries, categories) -> Decimal:
    return (
        entries.filter(work_order__wo_type__system_category__in=categories).aggregate(
            value=Sum("hours")
        )["value"]
        or ZERO
    ).quantize(CENT)


def preventive_split(entries) -> dict:
    """Heures préventives et correctives d'un ensemble de pointages, et la part du préventif."""
    preventive = _hours(entries, PREVENTIVE)
    corrective = _hours(entries, CORRECTIVE)
    both = preventive + corrective
    return {
        "preventive_hours": preventive,
        "corrective_hours": corrective,
        "preventive_share": ratio(preventive, both),
        "corrective_share": ratio(corrective, both),
    }


def scope_entries(scope: Scope):
    return TimeEntry.objects.filter(
        work_order__in=work_orders(scope),
        ended_at__isnull=False,
        started_at__gte=scope.start,
        started_at__lt=scope.end,
    )


def _tolerance_days(plan) -> int | None:
    days = [
        trigger.interval_value * UNIT_DAYS[trigger.interval_unit]
        for trigger in plan.triggers.all()
        if trigger.trigger_type == "TIME" and trigger.interval_value and trigger.interval_unit
    ]
    return math.ceil(min(days) * PM_TOLERANCE) if days else None


def _deadline(due: date, tolerance: int | None) -> date:
    sunday = due + timedelta(days=6 - due.weekday())
    return max(sunday, due + timedelta(days=tolerance or 0))


def pm_completion(scope: Scope, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    first = scope.start.astimezone(scope.tz).date()
    last = (scope.end - timedelta(microseconds=1)).astimezone(scope.tz).date()
    orders = (
        work_orders(scope)
        .filter(pm_plan__isnull=False, pm_due_date__gte=first, pm_due_date__lte=last)
        .exclude(base_state=BaseState.CANCELLED)
        .select_related("pm_plan")
        .prefetch_related("pm_plan__triggers")
    )
    due = on_time = 0
    tolerances: dict = {}
    for order in orders:
        if order.pm_plan_id not in tolerances:
            tolerances[order.pm_plan_id] = _tolerance_days(order.pm_plan)
        deadline = _deadline(order.pm_due_date, tolerances[order.pm_plan_id])
        done = order.base_state in (BaseState.COMPLETED, BaseState.CLOSED) and order.actual_end
        if not done:
            # Pas encore fait : compté échu seulement une fois son délai passé.
            if deadline < today:
                due += 1
            continue
        due += 1
        if order.actual_end.astimezone(scope.tz).date() <= deadline:
            on_time += 1
    return {"due": due, "on_time": on_time, "rate": ratio(on_time, due)}


def _capacity_people(site_ids):
    people = Employee.objects.filter(
        site_id__in=site_ids,
        status=EmployeeStatus.ACTIVE,
        category__in=availability.ON_SHIFT_CATEGORIES,
    ).select_related("site")
    traded = set(
        EmployeeTrade.objects.filter(employee__in=people).values_list("employee_id", flat=True)
    )
    return [person for person in people if person.pk in traded]


def backlog_weeks(site_ids, *, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    orders = (
        WorkOrder.objects.filter(site_id__in=site_ids, base_state__in=BACKLOG_STATES)
        .annotate(logged=Sum("time_entries__hours"))
        .prefetch_related("assignments")
    )
    remaining = ZERO
    without_estimate = 0
    for order in orders:
        # Heures prévues comme au planning (lot 17) : celles des affectations, sinon le temps
        # estimé de l'OT.
        assignments = list(order.assignments.all())
        planned = (
            sum((row.planned_hours or ZERO for row in assignments), ZERO)
            if assignments
            else order.estimated_hours or ZERO
        )
        if planned <= 0:
            without_estimate += 1
            continue
        remaining += max(planned - (order.logged or ZERO), ZERO)
    remaining = remaining.quantize(CENT)
    monday = today - timedelta(days=today.weekday())
    last = monday + timedelta(weeks=CAPACITY_WEEKS) - timedelta(days=1)
    total = sum(
        (
            availability.capacity(person, monday, last)["total"]
            for person in _capacity_people(site_ids)
        ),
        ZERO,
    )
    weekly = (total / CAPACITY_WEEKS).quantize(CENT)
    return {
        "remaining_hours": remaining,
        "weekly_capacity": weekly,
        "weeks": (remaining / weekly).quantize(CENT) if weekly else None,
        "without_estimate": without_estimate,
    }


def supplier_on_time(site_ids, *, today: date | None = None) -> dict:
    from apps.purchasing.services import quality

    today = today or timezone.localdate()
    rows = list(
        quality.receipt_lines(start=today - timedelta(days=365), end=today, site_ids=site_ids)
    )
    metrics = quality.receipt_metrics(rows)
    return {
        "received_lines": metrics["received_lines"],
        "on_time_rate": metrics["on_time_rate"],
        "conformity_rate": metrics["conformity_rate"],
    }


def advanced(scope: Scope) -> dict:
    return {
        "preventive": preventive_split(scope_entries(scope)),
        "pm": pm_completion(scope),
        "backlog": backlog_weeks(list(scope.site_ids)),
        "suppliers": supplier_on_time(list(scope.site_ids)),
    }
