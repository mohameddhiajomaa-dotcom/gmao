"""Planning et affectation (lot 17, SPEC 8 et 9.9).

Lecture : backlog (OT à planifier), événements d'une période (affectations planifiées, absences,
astreintes, jours fériés, surcharges ; postes et charge de chaque jour, bloc 6.1), affectations
« à réaffecter » (règle 15), candidats (affectation intelligente) et charge / capacité par
métier et par semaine. Écriture : dépôt d'un OT sur une personne et un créneau, toujours par
`labor.save_assignment` (règles 13 et 15).

Périmètre : le planificateur (ou qui modifie les OT) voit tout le site ; le chef d'équipe, les
personnes et les OT de ses équipes."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.core.rbac import has_site_perm
from apps.people.models import Absence, Employee, EmployeeStatus, Holiday, OnCallShift
from apps.people.services import availability
from apps.work.models import BaseState, WorkOrder, WorkOrderAssignment
from apps.work.permissions import CHANGE, EXECUTE_TEAM, PLAN, led_team_ids

ZERO = Decimal("0.00")
BACKLOG_STATES = (BaseState.APPROVED, BaseState.PLANNED, BaseState.WAITING_PARTS)
EDITABLE_STATES = BACKLOG_STATES + (BaseState.IN_PROGRESS,)
MAX_EVENT_DAYS = 62
MAX_WEEKS = 8


def planner_scope(user, site_id) -> tuple[bool, set]:
    """(voit tout le site ?, équipes menées). Refus sans aucun droit de planification."""
    if has_site_perm(user, PLAN, site_id) or has_site_perm(user, CHANGE, site_id):
        return True, set()
    if has_site_perm(user, EXECUTE_TEAM, site_id):
        teams = led_team_ids(user)
        if teams:
            return False, teams
    raise PermissionDenied(_("Vous ne planifiez pas sur ce site."))


def _hours(value) -> Decimal:
    return Decimal(value or 0).quantize(Decimal("0.01"))


def _scheduled(assignment) -> bool:
    return bool(assignment.employee_id and assignment.scheduled_start and assignment.scheduled_end)


def _orders(user, site_id, *, team_id=None):
    full, teams = planner_scope(user, site_id)
    rows = WorkOrder.objects.filter(site_id=site_id, base_state__in=BACKLOG_STATES)
    if not full:
        rows = rows.filter(team_id__in=teams)
    if team_id:
        rows = rows.filter(team_id=team_id)
    return rows


def backlog(user, *, site_id, team_id=None, trade_id=None) -> list[dict]:
    rows = (
        _orders(user, site_id, team_id=team_id)
        .select_related("wo_type", "asset__location", "location", "team")
        .prefetch_related("assignments__trade")
    )
    rows = list(rows)
    names = _Names(rows)
    result = []
    for order in rows:
        assignments = list(order.assignments.all())
        open_rows = [row for row in assignments if not _scheduled(row)]
        if assignments and not open_rows:
            continue
        by_trade: dict = {}
        for row in open_rows:
            entry = by_trade.setdefault(
                row.trade_id,
                {
                    "trade": row.trade_id,
                    "code": row.trade.code,
                    "name": row.trade.name,
                    "hours": ZERO,
                },
            )
            entry["hours"] += _hours(row.planned_hours)
        if trade_id and str(trade_id) not in {str(key) for key in by_trade}:
            continue
        hours = (
            sum((entry["hours"] for entry in by_trade.values()), ZERO)
            if assignments
            else _hours(order.estimated_hours)
        )
        target = order.asset or order.location
        result.append(
            {
                **_wo_fields(order, names),
                "out_of_week": False,
                "id": order.pk,
                "code": order.code,
                "title": order.title,
                "priority": order.priority,
                "wo_type_label": order.wo_type.label_fr if order.wo_type_id else "",
                "asset_code": target.code if target is not None else "",
                "site": order.site_id,
                "team": order.team_id,
                "team_name": order.team.name if order.team_id else "",
                "due_date": order.due_date,
                "base_state": order.base_state,
                "hours_to_plan": hours,
                "trades": sorted(by_trade.values(), key=lambda entry: entry["code"]),
                "assignment": open_rows[0].pk if open_rows else None,
            }
        )
    far = datetime.max.replace(tzinfo=None)
    result.sort(
        key=lambda row: (
            row["priority"] or 3,
            row["due_date"].replace(tzinfo=None) if row["due_date"] else far,
            row["code"],
        )
    )
    return result


def _window(site, start: date, end: date) -> tuple[datetime, datetime]:
    if end < start:
        raise ValidationError({"to": [_("La fin précède le début.")]})
    if (end - start).days + 1 > MAX_EVENT_DAYS:
        raise ValidationError({"to": [_("Période limitée à 62 jours.")]})
    zone = availability.site_zone(site)
    return (
        datetime.combine(start, datetime.min.time(), tzinfo=zone),
        datetime.combine(end + timedelta(days=1), datetime.min.time(), tzinfo=zone),
    )


def resources(user, site_id, *, team_id=None) -> list[Employee]:
    full, teams = planner_scope(user, site_id)
    rows = (
        Employee.objects.filter(
            site_id=site_id,
            status=EmployeeStatus.ACTIVE,
            category__in=availability.ON_SHIFT_CATEGORIES,
        )
        .select_related("team", "site")
        .prefetch_related("trades__trade")
    )
    if not full:
        rows = rows.filter(team_id__in=teams)
    if team_id:
        rows = rows.filter(team_id=team_id)
    return list(rows.order_by("team__name", "last_name", "first_name"))


def _trades_of(person) -> dict:
    rows = sorted(person.trades.all(), key=lambda row: (not row.is_primary, row.trade.code))
    return {
        "trades": [{"id": row.trade_id, "code": row.trade.code} for row in rows],
        "primary_trade": rows[0].trade_id if rows else None,
    }


def _chain(path: str) -> list[str]:
    """Identifiants d'un chemin matérialisé (racine d'abord, nœud compris)."""
    return [str(UUID(part)) for part in path.split("/") if part]


def _place(order):
    """Emplacement d'un OT : celui de sa machine, sinon le sien."""
    if order.asset_id and order.asset.location_id:
        return order.asset.location
    return order.location if order.location_id else None


class _Names:
    """Noms des emplacements et des machines cités par des OT (une requête chacun)."""

    def __init__(self, orders):
        from apps.assets.models import Asset
        from apps.locations.models import Location

        orders = list(orders)
        places = {key for order in orders if (place := _place(order)) for key in _chain(place.path)}
        roots = {_chain(order.asset.path)[0] for order in orders if order.asset_id}
        self.locations = {
            str(pk): name
            for pk, name in Location.objects.filter(pk__in=places).values_list("pk", "name")
        }
        self.machines = {
            str(pk): {"id": pk, "code": code, "name": name}
            for pk, code, name in Asset.objects.filter(pk__in=roots).values_list(
                "pk", "code", "name"
            )
        }


def _wo_fields(order, names: _Names) -> dict:
    """Champs d'un OT pour le filtre et les synthèses du Planning (bloc 6.4)."""
    from django.utils import timezone

    from apps.work.models.workflow import OPEN_STATES

    asset = order.asset if order.asset_id else None
    place = _place(order)
    week_start, week_end = due_week(order.pm_due_date)
    machine = names.machines.get(_chain(asset.path)[0]) if asset is not None else None
    return {
        "wo_type": order.wo_type_id,
        "wo_type_label": order.wo_type.label_fr if order.wo_type_id else "",
        "wo_category": order.wo_type.system_category if order.wo_type_id else "",
        "team": order.team_id,
        "team_name": order.team.name if order.team_id else "",
        "pm_due_date": order.pm_due_date,
        "due_week_start": week_start,
        "due_week_end": week_end,
        "overdue": bool(
            order.due_date and order.due_date < timezone.now() and order.base_state in OPEN_STATES
        ),
        "asset_criticality": asset.criticality if asset is not None else "",
        "asset_class": asset.asset_class_id if asset is not None else None,
        "machine": machine,
        "locations": [
            {"id": key, "name": names.locations.get(key, "")}
            for key in (_chain(place.path) if place is not None else [])
        ],
    }


EVENT_RELATED = (
    "work_order__site",
    "work_order__wo_type",
    "work_order__team",
    "work_order__asset__location",
    "work_order__location",
    "trade",
)


def _event(assignment, names: _Names | None = None) -> dict:
    order = assignment.work_order
    names = names if names is not None else _Names([order])
    out_of_week = False
    week_start, week_end = due_week(order.pm_due_date)
    if week_start is not None and assignment.scheduled_start is not None:
        placed = assignment.scheduled_start.astimezone(availability.site_zone(order.site)).date()
        out_of_week = not (week_start <= placed <= week_end)
    return {
        **_wo_fields(order, names),
        "out_of_week": out_of_week,
        "id": assignment.pk,
        "work_order": order.pk,
        "code": order.code,
        "title": order.title,
        "employee": assignment.employee_id,
        "start": assignment.scheduled_start,
        "end": assignment.scheduled_end,
        "hours": _hours(assignment.planned_hours),
        "priority": order.priority,
        "base_state": order.base_state,
        "trade_code": assignment.trade.code,
        "check_result": assignment.check_result,
        "to_reassign": assignment.to_reassign,
        "editable": order.base_state in EDITABLE_STATES,
    }


def events(user, *, site_id, start: date, end: date, team_id=None) -> dict:
    from apps.core.models import Site

    site = Site.objects.get(pk=site_id)
    window_start, window_end = _window(site, start, end)
    people = resources(user, site_id, team_id=team_id)
    ids = [person.pk for person in people]
    assignments = list(
        WorkOrderAssignment.objects.filter(
            employee_id__in=ids,
            scheduled_start__lt=window_end,
            scheduled_end__gt=window_start,
            work_order__deleted_at__isnull=True,
        )
        .exclude(work_order__base_state=BaseState.CANCELLED)
        .select_related(*EVENT_RELATED)
        .order_by("scheduled_start")
    )
    names = _Names(row.work_order for row in assignments)
    zone = availability.site_zone(site)
    load: dict = defaultdict(lambda: ZERO)
    for row in assignments:
        load[(row.employee_id, row.scheduled_start.astimezone(zone).date())] += _hours(
            row.planned_hours
        )
    shifts, loads, overloads = [], [], []
    for person in people:
        slots = availability.shifts(person, start, end)
        shifts.extend(
            {"employee": person.pk, "start": slot.starts_at, "end": slot.ends_at, "code": slot.code}
            for slot in slots
            if slot.starts_at < window_end and slot.ends_at > window_start
        )
        days = availability.capacity(person, start, end, slots=slots)["days"]
        for row in days:
            day, hours = row["day"], row["hours"]
            entry = {
                "employee": person.pk,
                "day": day,
                "load": load.get((person.pk, day), ZERO),
                "capacity": hours,
            }
            loads.append(entry)
            if entry["load"] > hours:
                overloads.append(entry)
    shifts.sort(key=lambda row: row["start"])
    return {
        "resources": [
            {
                "id": person.pk,
                "name": person.full_name,
                "team": person.team_id,
                "team_name": person.team.name if person.team_id else "",
                **_trades_of(person),
            }
            for person in people
        ],
        "assignments": [_event(row, names) for row in assignments],
        "absences": [
            {
                "id": row.pk,
                "employee": row.employee_id,
                "start": row.starts_at,
                "end": row.ends_at,
                "absence_type": row.absence_type,
            }
            for row in Absence.objects.filter(
                employee_id__in=ids, starts_at__lt=window_end, ends_at__gt=window_start
            ).order_by("starts_at")
        ],
        "on_call": [
            {"id": row.pk, "employee": row.employee_id, "start": row.starts_at, "end": row.ends_at}
            for row in OnCallShift.objects.filter(
                employee_id__in=ids, starts_at__lt=window_end, ends_at__gt=window_start
            ).order_by("starts_at")
        ],
        "holidays": [
            {"day": row.day, "name": row.name}
            for row in Holiday.objects.filter(
                Q(site_id=site_id) | Q(site__isnull=True),
                organisation_id=site.organisation_id,
                day__gte=start,
                day__lte=end,
            ).order_by("day")
        ],
        "overloads": overloads,
        "shifts": shifts,
        "loads": loads,
    }


def to_reassign(user, *, site_id) -> list[dict]:
    full, teams = planner_scope(user, site_id)
    rows = WorkOrderAssignment.objects.filter(
        to_reassign=True,
        work_order__site_id=site_id,
        work_order__base_state__in=EDITABLE_STATES,
        work_order__deleted_at__isnull=True,
    ).select_related("employee", *EVENT_RELATED)
    if not full:
        rows = rows.filter(Q(work_order__team_id__in=teams) | Q(employee__team_id__in=teams))
    rows = list(rows.order_by("scheduled_start"))
    names = _Names(row.work_order for row in rows)
    return [
        {
            **_event(row, names),
            "employee_name": row.employee.full_name if row.employee_id else "",
            "reason": row.to_reassign_reason,
        }
        for row in rows
    ]


def _after_scheduling(work_order, user) -> None:
    """Dates prévues de l'OT = créneaux ; « Approuvé » → « Planifié » si le workflow le permet."""
    from apps.work.services import workflow

    slots = list(
        work_order.assignments.filter(
            scheduled_start__isnull=False, scheduled_end__isnull=False
        ).values_list("scheduled_start", "scheduled_end")
    )
    if slots:
        WorkOrder.objects.filter(pk=work_order.pk).update(
            planned_start=min(start for start, _end in slots),
            planned_end=max(end for _start, end in slots),
        )
    work_order.refresh_from_db()
    if work_order.base_state != BaseState.APPROVED or not slots:
        return
    for row in workflow.available_transitions(work_order, user):
        target = row["to_status"]
        if target.base_state == BaseState.PLANNED and not row["missing"]:
            if not row["comment_required"]:
                workflow.apply_transition(work_order, to_status=target, user=user)
            return


def due_week(due: date | None) -> tuple[date, date] | tuple[None, None]:
    """Semaine d'échéance d'un préventif (bloc 6.2) : du lundi au dimanche de la semaine ISO."""
    if due is None:
        return None, None
    monday = _monday(due)
    return monday, monday + timedelta(days=6)


class ConfirmationRequiredError(Exception):
    """Déplacement à confirmer (bloc 6.2, E61) : préventif hors de sa semaine d'échéance ou
    changement d'équipe. `checks` : voir `move_checks`."""

    def __init__(self, checks: dict, *, can_confirm: bool = True):
        super().__init__("confirmation required")
        self.checks = checks
        self.reason_required = checks["out_of_week"] is not None
        # Hors semaine, seul le planificateur confirme : la fiche le dit avant la saisie.
        self.can_confirm = can_confirm


def _day_load(employee, day: date, zone, *, exclude=None) -> Decimal:
    day_start = datetime.combine(day, datetime.min.time(), tzinfo=zone)
    rows = _booked(employee.pk, day_start, day_start + timedelta(days=1))
    if exclude is not None and exclude.pk:
        rows = rows.exclude(pk=exclude.pk)
    return sum((_hours(row.planned_hours) for row in rows), ZERO)


def move_checks(work_order, employee, start: datetime, end: datetime, assignment=None) -> dict:
    """Contrôles d'un dépôt ou d'un déplacement : semaine d'échéance, équipe, charge du jour."""
    zone = availability.site_zone(work_order.site)
    placed_on = start.astimezone(zone).date()
    out_of_week = None
    week_start, week_end = due_week(work_order.pm_due_date)
    if week_start is not None and not (week_start <= placed_on <= week_end):
        out_of_week = {
            "due_date": work_order.pm_due_date,
            "week_start": week_start,
            "week_end": week_end,
            "week_number": work_order.pm_due_date.isocalendar()[1],
            "placed_on": placed_on,
            "gap_days": (placed_on - work_order.pm_due_date).days,
        }
    previous = assignment.employee if assignment is not None and assignment.employee_id else None
    from_team = previous.team if previous is not None else work_order.team
    team_change = None
    if from_team is not None and employee.team_id and employee.team_id != from_team.pk:
        team_change = {
            "from_team": from_team.pk,
            "from_team_name": from_team.name,
            "to_team": employee.team_id,
            "to_team_name": employee.team.name,
            "from_employee_name": previous.full_name if previous is not None else "",
            "to_employee_name": employee.full_name,
        }
    before = _day_load(employee, placed_on, zone, exclude=assignment)
    days = availability.capacity(employee, placed_on, placed_on)["days"]
    return {
        "out_of_week": out_of_week,
        "team_change": team_change,
        "load": {
            "day": placed_on,
            "before": before,
            "after": before + _hours(Decimal((end - start).total_seconds()) / Decimal(3600)),
            "capacity": days[0]["hours"] if days else ZERO,
        },
    }


def schedule(
    work_order,
    *,
    user,
    employee,
    start: datetime,
    end: datetime,
    assignment: WorkOrderAssignment | None = None,
    override_reason: str = "",
    confirm_reason: str | None = None,
) -> tuple[WorkOrderAssignment, list[str]]:
    """Dépose l'OT sur `employee` de `start` à `end` (backlog) ou déplace `assignment`.

    Bloc 6.2 : un préventif hors de sa semaine d'échéance ou un changement d'équipe lève
    `ConfirmationRequiredError` tant que `confirm_reason` vaut `None` ; hors semaine, le motif
    est obligatoire et seul le planificateur (droit de planifier ou de modifier) confirme."""
    from django.db import transaction

    from apps.work.models import WorkOrderScheduleChange
    from apps.work.permissions import can_assign
    from apps.work.services import labor

    if not can_assign(user, work_order):
        raise PermissionDenied(_("Vous ne planifiez pas cet OT."))
    full, teams = planner_scope(user, work_order.site_id)
    if not full and employee.team_id not in teams:
        raise PermissionDenied(_("Cette personne n'est pas dans votre équipe."))
    if start is None or end is None or end <= start:
        raise ValidationError({"end": [_("La fin du créneau doit suivre son début.")]})
    duration = _hours(Decimal((end - start).total_seconds()) / Decimal(3600))
    checks = move_checks(work_order, employee, start, end, assignment)
    if checks["out_of_week"] or checks["team_change"]:
        if confirm_reason is None:
            raise ConfirmationRequiredError(checks, can_confirm=full or not checks["out_of_week"])
        if checks["out_of_week"]:
            if not full:
                raise PermissionDenied(
                    _("Hors semaine d'échéance : à faire confirmer par le planificateur.")
                )
            if not confirm_reason.strip():
                raise ValidationError(
                    {"confirm_reason": [_("Motif obligatoire hors de la semaine d'échéance.")]}
                )
    with transaction.atomic():
        if assignment is None:
            open_rows = list(
                work_order.assignments.filter(
                    Q(employee__isnull=True) | Q(scheduled_start__isnull=True)
                ).order_by("created_at")
            )
            trades = set(employee.trades.values_list("trade_id", flat=True))
            assignment = next((row for row in open_rows if row.trade_id in trades), None) or (
                open_rows[0] if open_rows else None
            )
            if assignment is None:
                primary = employee.trades.filter(is_primary=True).first() or employee.trades.first()
                if primary is None:
                    raise ValidationError({"employee": [_("Cette personne n'a aucun métier.")]})
                assignment = WorkOrderAssignment(
                    work_order=work_order, trade_id=primary.trade_id, planned_hours=duration
                )
        else:
            assignment.planned_hours = duration
        previous = {
            "from_employee": assignment.employee if assignment.employee_id else None,
            "from_start": assignment.scheduled_start,
            "from_end": assignment.scheduled_end,
        }
        assignment.employee = employee
        assignment.scheduled_start = start
        assignment.scheduled_end = end
        assignment, warnings = labor.save_assignment(
            assignment, user=user, override_reason=override_reason
        )
        if checks["out_of_week"] or checks["team_change"]:
            team_change = checks["team_change"]
            WorkOrderScheduleChange.objects.create(
                work_order=work_order,
                assignment=assignment,
                from_team_id=team_change["from_team"] if team_change else work_order.team_id,
                to_team_id=employee.team_id,
                to_employee=employee,
                to_start=start,
                to_end=end,
                due_date=work_order.pm_due_date,
                out_of_week=checks["out_of_week"] is not None,
                team_changed=team_change is not None,
                reason=(confirm_reason or "").strip(),
                changed_by=user,
                **previous,
            )
            if team_change:
                planned = work_order.assignments.filter(
                    employee__isnull=False, scheduled_start__isnull=False
                ).values_list("employee__team_id", flat=True)
                if all(team == employee.team_id for team in planned):
                    WorkOrder.objects.filter(pk=work_order.pk).update(team_id=employee.team_id)
        _after_scheduling(work_order, user)
    return assignment, warnings


def _monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def _booked(employee_id, start: datetime, end: datetime, *, exclude_order=None):
    rows = WorkOrderAssignment.objects.filter(
        employee_id=employee_id,
        scheduled_start__lt=end,
        scheduled_end__gt=start,
        work_order__deleted_at__isnull=True,
    ).exclude(work_order__base_state__in=(BaseState.CANCELLED, BaseState.CLOSED))
    if exclude_order is not None:
        rows = rows.exclude(work_order_id=exclude_order.pk)
    return rows.select_related("work_order")


def candidates(work_order, *, user, start: datetime, end: datetime, trade=None) -> list[dict]:
    """Affectation intelligente (SPEC 9.9) : conditions remplies d'abord, puis charge."""
    from apps.work.services import requirements

    if end <= start:
        raise ValidationError({"end": [_("La fin du créneau doit suivre son début.")]})
    people = resources(user, work_order.site_id)
    zone = availability.site_zone(work_order.site)
    first_day = start.astimezone(zone).date()
    last_day = end.astimezone(zone).date()
    monday = _monday(first_day)
    rows = []
    for person in people:
        issues: list[dict] = []
        absent = Absence.objects.filter(
            employee_id=person.pk, starts_at__lt=end, ends_at__gt=start
        ).exists()
        slots = availability.shifts(person, first_day - timedelta(days=1), last_day)
        on_shift = any(slot.starts_at < end and slot.ends_at > start for slot in slots)
        if absent:
            issues.append({"kind": "AVAILABILITY", "message": _("Absent sur le créneau.")})
        elif not on_shift:
            issues.append({"kind": "AVAILABILITY", "message": _("Pas en poste sur le créneau.")})
        clash = _booked(person.pk, start, end, exclude_order=work_order).first()
        if clash is not None:
            issues.append(
                {
                    "kind": "AVAILABILITY",
                    "message": _("Déjà affecté sur %(code)s.") % {"code": clash.work_order.code},
                }
            )
        if trade is not None and not person.trades.filter(trade_id=trade.pk).exists():
            issues.append(
                {
                    "kind": "TRADE",
                    "message": _("N'a pas le métier %(name)s.") % {"name": trade.name},
                }
            )
        for kind, message in requirements.check_assignment_detailed(work_order, person, first_day):
            issues.append({"kind": kind, "message": message})
        week_start = datetime.combine(monday, datetime.min.time(), tzinfo=zone)
        load = sum(
            (
                _hours(row.planned_hours)
                for row in _booked(person.pk, week_start, week_start + timedelta(days=7))
            ),
            ZERO,
        )
        capacity = availability.capacity(person, monday, monday + timedelta(days=6))["total"]
        rows.append(
            {
                "employee": person.pk,
                "name": person.full_name,
                "team_name": person.team.name if person.team_id else "",
                "ok": not issues,
                "issues": issues,
                "load_hours": load,
                "capacity_hours": _hours(capacity),
            }
        )
    rows.sort(
        key=lambda row: (
            not row["ok"],
            row["load_hours"] / row["capacity_hours"] if row["capacity_hours"] else Decimal(99),
            row["name"],
        )
    )
    return rows


def load_capacity(user, *, site_id, start: date, weeks: int = 4, team_id=None) -> dict:
    """Charge (créneaux planifiés) et capacité (calendriers) par semaine et par métier."""
    from apps.core.models import Site
    from apps.people.models import EmployeeTrade, Trade

    if weeks < 1 or weeks > MAX_WEEKS:
        raise ValidationError({"weeks": [_("De 1 à 8 semaines.")]})
    site = Site.objects.get(pk=site_id)
    zone = availability.site_zone(site)
    first = _monday(start)
    mondays = [first + timedelta(weeks=index) for index in range(weeks)]
    last = mondays[-1] + timedelta(days=6)
    people = resources(user, site_id, team_id=team_id)
    primary = {}
    for row in EmployeeTrade.objects.filter(employee__in=people).order_by(
        "-is_primary", "created_at"
    ):
        primary.setdefault(row.employee_id, row.trade_id)
    capacity: dict = defaultdict(lambda: ZERO)
    for person in people:
        trade_id = primary.get(person.pk)
        if trade_id is None:
            continue
        for day in availability.capacity(person, first, last)["days"]:
            capacity[(_monday(day["day"]), trade_id)] += day["hours"]
    window_start = datetime.combine(first, datetime.min.time(), tzinfo=zone)
    window_end = datetime.combine(last + timedelta(days=1), datetime.min.time(), tzinfo=zone)
    load: dict = defaultdict(lambda: ZERO)
    for row in WorkOrderAssignment.objects.filter(
        employee__in=people,
        scheduled_start__gte=window_start,
        scheduled_start__lt=window_end,
        work_order__deleted_at__isnull=True,
    ).exclude(work_order__base_state=BaseState.CANCELLED):
        load[(_monday(row.scheduled_start.astimezone(zone).date()), row.trade_id)] += _hours(
            row.planned_hours
        )
    trades = {
        trade.pk: trade for trade in Trade.objects.filter(organisation_id=site.organisation_id)
    }
    keys = sorted(
        set(capacity) | set(load),
        key=lambda key: (key[0], trades[key[1]].code if key[1] in trades else ""),
    )
    pending: dict = {}
    for order in backlog(user, site_id=site_id, team_id=team_id):
        if not order["trades"]:
            entry = pending.setdefault(None, {"trade": None, "code": "", "name": "", "hours": ZERO})
            entry["hours"] += order["hours_to_plan"]
        for row in order["trades"]:
            entry = pending.setdefault(row["trade"], {**row, "hours": ZERO})
            entry["hours"] += row["hours"]
    return {
        "weeks": mondays,
        "rows": [
            {
                "week": week,
                "trade": trade_id,
                "code": trades[trade_id].code if trade_id in trades else "",
                "name": trades[trade_id].name if trade_id in trades else "",
                "load": load.get((week, trade_id), ZERO),
                "capacity": capacity.get((week, trade_id), ZERO),
            }
            for week, trade_id in keys
        ],
        "backlog": sorted(pending.values(), key=lambda row: row["code"]),
    }
