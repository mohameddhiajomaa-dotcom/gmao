"""Main d'œuvre d'un OT : prévue (métier, intervenant, heures) et réelle (pointages, chronomètre),
valorisée au taux individuel du jour, sinon au coût standard du métier (E56). Un seul chronomètre
actif par personne. Un changement de taux revalorise les pointages de la période."""

from dataclasses import dataclass
from datetime import datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common import clock
from apps.common.exceptions import BusinessRuleError
from apps.core.models import EventType
from apps.core.rbac import has_site_perm
from apps.core.services.notifications import notify
from apps.people.models import EmployeeCategory, EmployeeStatus, RateBasis
from apps.people.services.rates import RateChange, applicable_rate, rate_on
from apps.work.models import BaseState, CheckResult, TimeEntry, TimeOrigin, WorkOrderAssignment
from apps.work.permissions import EXECUTE, EXECUTE_TEAM, can_change, employee_of, led_team_ids
from apps.work.services import costs
from apps.work.services.orders import ensure_editable
from apps.work.services.reassign import overlaps_absence

THOUSANDTH = Decimal("0.001")
HUNDREDTH = Decimal("0.01")
MAX_HOURS = Decimal("24")


def _money(value: Decimal) -> Decimal:
    return value.quantize(THOUSANDTH, rounding=ROUND_HALF_UP)


# Main d'œuvre prévue


def planned_cost(assignment: WorkOrderAssignment, on=None) -> Decimal | None:
    """Heures × effectif × taux de l'intervenant (individuel, sinon standard, E56), sinon coût
    standard du métier en catégorie Technicien (E32)."""
    on = on or timezone.localdate(assignment.scheduled_start or timezone.now())
    if assignment.employee_id is not None:
        rate, _basis = applicable_rate(assignment.employee, on)
    else:
        row = rate_on(assignment.trade_id, EmployeeCategory.TECHNICIAN, on)
        rate = row.hourly_cost if row else None
    if rate is None:
        return None
    return _money(assignment.planned_hours * assignment.headcount * rate)


def _apply_requirements(assignment: WorkOrderAssignment, *, user, override_reason: str) -> None:
    """Règle 13 (lot 14.2) : exigences de l'OT contrôlées pour l'intervenant, à la date du créneau.
    Mode `BLOCK` : refus sauf forçage motivé par un planificateur ; `WARN` : avertissement."""
    from apps.work.services import requirements

    employee = assignment.employee
    work_order = assignment.work_order
    reason = (override_reason or "").strip()
    issues: list[str] = []
    if employee is not None:
        moment = assignment.scheduled_start or timezone.now()
        detailed = requirements.check_assignment_detailed(
            work_order, employee, timezone.localtime(moment).date()
        )
        # Règle 14 : un externe sans accueil sécurité valide n'est jamais affecté (aucun mode,
        # aucun forçage ne le permet).
        blocking = [message for kind, message in detailed if kind in requirements.BLOCKING_KINDS]
        if blocking:
            raise ValidationError({"employee": blocking})
        issues = [message for _kind, message in detailed]
    assignment.checks = issues
    assignment.override_reason = ""
    assignment.overridden_by = None
    if not issues:
        assignment.check_result = CheckResult.OK
        return
    if requirements.control_mode(work_order.organisation) == requirements.WARN:
        assignment.check_result = CheckResult.WARNING
        if reason:
            assignment.override_reason = reason
            assignment.overridden_by = user
        return
    if not reason:
        raise ValidationError({"employee": issues})
    if not has_site_perm(user, "work.plan_workorder", work_order.site_id):
        raise ValidationError(
            {"override_reason": [_("Seul un planificateur peut forcer une affectation.")]}
        )
    assignment.check_result = CheckResult.OVERRIDDEN
    assignment.override_reason = reason
    assignment.overridden_by = user


@transaction.atomic
def save_assignment(
    assignment: WorkOrderAssignment, *, user, override_reason: str = ""
) -> tuple[WorkOrderAssignment, list]:
    work_order = assignment.work_order
    ensure_editable(work_order)
    errors: dict[str, list[str]] = {}
    if assignment.trade.organisation_id != work_order.organisation_id:
        errors["trade"] = [_("Métier inconnu.")]
    employee = assignment.employee
    if employee is not None and (
        employee.site_id != work_order.site_id or employee.status != EmployeeStatus.ACTIVE
    ):
        errors["employee"] = [_("Choisissez une personne active du site de l'OT.")]
    if assignment.planned_hours is None or assignment.planned_hours <= 0:
        errors["planned_hours"] = [_("Les heures prévues doivent être supérieures à zéro.")]
    if (assignment.headcount or 0) < 1:
        errors["headcount"] = [_("L'effectif est d'au moins une personne.")]
    if (
        assignment.scheduled_start
        and assignment.scheduled_end
        and assignment.scheduled_end < assignment.scheduled_start
    ):
        errors["scheduled_end"] = [_("La fin du créneau précède son début.")]
    if errors:
        raise ValidationError(errors)
    previous_employee_id = None
    previous = None
    if assignment.pk:
        previous = (
            WorkOrderAssignment.objects.filter(pk=assignment.pk)
            .values_list("employee_id", "scheduled_start", "scheduled_end")
            .first()
        )
        previous_employee_id = previous[0] if previous else None
    else:
        assignment.created_by = user
    current = (assignment.employee_id, assignment.scheduled_start, assignment.scheduled_end)
    if previous is not None and tuple(previous) != current:
        assignment.to_reassign = False  # règle 15 : intervenant ou créneau revu
        assignment.to_reassign_reason = ""
    if previous is None or tuple(previous) != current or override_reason.strip():
        _apply_requirements(assignment, user=user, override_reason=override_reason)
    assignment.updated_by = user
    assignment.save()
    warnings = list(assignment.checks) if assignment.check_result != CheckResult.OK else []
    if (
        employee is not None
        and assignment.scheduled_start
        and assignment.scheduled_end
        and overlaps_absence(employee.pk, assignment.scheduled_start, assignment.scheduled_end)
    ):
        warnings.append(_("Cette personne est absente sur ce créneau."))
    if employee is not None and not employee.trades.filter(trade_id=assignment.trade_id).exists():
        warnings.append(_("Ce métier n'est pas parmi ceux de la personne."))
    if (
        employee is not None
        and employee.user_id is not None
        and employee.pk != previous_employee_id
        and employee.user_id != getattr(user, "pk", None)
    ):
        notify(
            [employee.user],
            EventType.WO_ASSIGNED,
            title=_("%(code)s vous est affecté") % {"code": work_order.code},
            body=work_order.title,
            link=f"/work-orders/{work_order.pk}",
        )
    costs.refresh(work_order)
    return assignment, warnings


@transaction.atomic
def delete_assignment(assignment: WorkOrderAssignment, *, user) -> None:
    work_order = assignment.work_order
    ensure_editable(work_order)
    assignment.delete()
    costs.refresh(work_order)


# Main d'œuvre réelle


def _check_employee(work_order, user, employee) -> None:
    """Qui peut pointer pour qui (E32) : avec les droits du site, pour tout le personnel du site ;
    le chef d'équipe pour les membres de ses équipes ; le technicien pour lui-même."""
    errors: dict[str, list[str]] = {}
    if employee.site_id != work_order.site_id or employee.status != EmployeeStatus.ACTIVE:
        errors["employee"] = [_("Choisissez une personne active du site de l'OT.")]
        raise ValidationError(errors)
    if has_site_perm(user, EXECUTE, work_order.site_id) or can_change(user, work_order):
        return
    own = employee_of(user)
    if own is not None and own.pk == employee.pk:
        return
    if has_site_perm(user, EXECUTE_TEAM, work_order.site_id) and employee.team_id in led_team_ids(
        user
    ):
        return
    raise ValidationError({"employee": [_("Vous ne pouvez pointer que vos propres heures.")]})


def _resolve_employee(user, employee):
    if employee is not None:
        return employee
    own = employee_of(user)
    if own is None:
        raise ValidationError(
            {"employee": [_("Aucune fiche du personnel n'est liée à votre compte.")]}
        )
    return own


def _value(entry: TimeEntry) -> None:
    on = timezone.localdate(entry.started_at)
    entry.hourly_rate, entry.rate_basis = applicable_rate(entry.employee, on)
    entry.cost = None if entry.hourly_rate is None else _money(entry.hours * entry.hourly_rate)


@dataclass(frozen=True)
class RevalueResult:
    count: int
    delta: Decimal


def revalue(entries) -> RevalueResult:
    """Revalorise des pointages terminés au taux applicable de leur jour, puis recalcule les
    coûts des OT touchés (clôturés compris : seuls les montants changent)."""
    changed: list[TimeEntry] = []
    delta = Decimal("0")
    # Lot 24.3 : les coûts passés d'une personne anonymisée ne bougent plus (taux supprimés).
    rows = entries.filter(
        ended_at__isnull=False, hours__isnull=False, employee__anonymized_at__isnull=True
    ).select_related("employee")
    for entry in rows.prefetch_related("employee__trades"):
        before = (entry.hourly_rate, entry.cost, entry.rate_basis)
        _value(entry)
        if (entry.hourly_rate, entry.cost, entry.rate_basis) != before:
            delta += (entry.cost or 0) - (before[1] or 0)
            changed.append(entry)
    TimeEntry.objects.bulk_update(changed, ["hourly_rate", "cost", "rate_basis"])
    from apps.work.models import WorkOrder

    for work_order in WorkOrder.objects.filter(pk__in={row.work_order_id for row in changed}):
        costs.refresh(work_order)
    return RevalueResult(count=len(changed), delta=_money(delta))


def _moment(day, tz) -> datetime:
    return timezone.make_aware(datetime.combine(day, time.min), tz)


def on_rate_change(change: RateChange) -> None:
    """Écouteur de `people.services.rates` : pointages de la période (un jour de marge de chaque
    côté pour les fuseaux ; `revalue` recalcule au jour exact)."""
    tz = timezone.get_current_timezone()
    since = _moment(change.start, tz) - timedelta(days=1)
    entries = TimeEntry.objects.filter(started_at__gte=since)
    if change.end is not None:
        entries = entries.filter(started_at__lt=_moment(change.end, tz) + timedelta(days=2))
    if change.employee_id is not None:
        entries = entries.filter(employee_id=change.employee_id)
    else:
        entries = entries.filter(
            rate_basis__in=[RateBasis.STANDARD, RateBasis.NONE],
            employee__category=change.category,
            employee__trades__trade_id=change.trade_id,
            employee__trades__is_primary=True,
        )
    revalue(entries)


def _check_week(employee, *moments) -> None:
    """Feuille de temps soumise ou validée : les pointages de sa semaine sont verrouillés."""
    from apps.work.services import timesheets

    timesheets.check_unlocked(employee, *moments)


@transaction.atomic
def start_timer(work_order, *, user, employee=None) -> TimeEntry:
    ensure_editable(work_order)
    employee = _resolve_employee(user, employee)
    _check_employee(work_order, user, employee)
    if work_order.base_state != BaseState.IN_PROGRESS:
        raise BusinessRuleError(
            _("Démarrez l'OT pour lancer le chronomètre."), code="not_in_progress"
        )
    running = (
        TimeEntry.objects.select_for_update()
        .filter(employee=employee, ended_at__isnull=True)
        .select_related("work_order")
        .first()
    )
    if running is not None:
        raise BusinessRuleError(
            _("Un chronomètre est déjà en cours sur %(code)s.") % {"code": running.work_order.code},
            code="timer_running",
        )
    moment = clock.now()
    _check_week(employee, moment)
    return TimeEntry.objects.create(
        work_order=work_order,
        employee=employee,
        started_at=moment,
        origin=TimeOrigin.TIMER,
        created_by=user,
        updated_by=user,
    )


@transaction.atomic
def stop_timer(work_order, *, user, employee=None) -> TimeEntry:
    employee = _resolve_employee(user, employee)
    _check_employee(work_order, user, employee)
    entry = (
        TimeEntry.objects.select_for_update()
        .filter(work_order=work_order, employee=employee, ended_at__isnull=True)
        .first()
    )
    if entry is None:
        raise BusinessRuleError(_("Aucun chronomètre en cours sur cet OT."), code="no_timer")
    entry.ended_at = clock.now()
    seconds = (entry.ended_at - entry.started_at).total_seconds()
    hours = (Decimal(seconds) / Decimal(3600)).quantize(HUNDREDTH, rounding=ROUND_HALF_UP)
    entry.hours = max(hours, HUNDREDTH)
    _value(entry)
    entry.updated_by = user
    entry.save()
    costs.refresh(work_order)
    return entry


def _validate_period(started_at, hours, ended_at) -> Decimal:
    errors: dict[str, list[str]] = {}
    now = timezone.now()
    if started_at is None:
        raise ValidationError({"started_at": [_("Ce champ est obligatoire.")]})
    if started_at > now:
        errors["started_at"] = [_("Un pointage ne peut pas être dans le futur.")]
    if hours is None and ended_at is not None:
        hours = (Decimal((ended_at - started_at).total_seconds()) / Decimal(3600)).quantize(
            HUNDREDTH, rounding=ROUND_HALF_UP
        )
    if hours is None:
        errors["hours"] = [_("Indiquez les heures ou l'heure de fin.")]
    elif hours <= 0 or hours > MAX_HOURS:
        errors["hours"] = [_("Entre 0 et 24 heures.")]
    elif started_at + timedelta(hours=float(hours)) > now + timedelta(minutes=1):
        errors["hours"] = [_("Un pointage ne peut pas se terminer dans le futur.")]
    if errors:
        raise ValidationError(errors)
    return hours


@transaction.atomic
def add_time_entry(
    work_order, *, user, employee, started_at, hours=None, ended_at=None, comment: str = ""
) -> TimeEntry:
    ensure_editable(work_order)
    _check_employee(work_order, user, employee)
    if work_order.actual_start is None:
        raise BusinessRuleError(
            _("Les heures se saisissent une fois l'OT démarré."), code="not_started"
        )
    hours = _validate_period(started_at, hours, ended_at)
    _check_week(employee, started_at)
    entry = TimeEntry(
        work_order=work_order,
        employee=employee,
        started_at=started_at,
        ended_at=started_at + timedelta(hours=float(hours)),
        hours=hours,
        origin=TimeOrigin.MANUAL,
        comment=(comment or "").strip(),
        created_by=user,
        updated_by=user,
    )
    _value(entry)
    entry.save()
    costs.refresh(work_order)
    return entry


EDITABLE_ENTRY_FIELDS = {"started_at", "hours", "comment"}


@transaction.atomic
def update_time_entry(entry: TimeEntry, *, user, **changes) -> TimeEntry:
    work_order = entry.work_order
    ensure_editable(work_order)
    if entry.is_running:
        raise BusinessRuleError(_("Arrêtez d'abord le chronomètre."), code="running")
    _check_employee(work_order, user, entry.employee)
    unknown = set(changes) - EDITABLE_ENTRY_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    _check_week(entry.employee, entry.started_at, changes.get("started_at"))
    for field, value in changes.items():
        setattr(entry, field, value.strip() if field == "comment" else value)
    entry.hours = _validate_period(entry.started_at, entry.hours, None)
    entry.ended_at = entry.started_at + timedelta(hours=float(entry.hours))
    _value(entry)
    entry.updated_by = user
    entry.save()
    costs.refresh(work_order)
    return entry


@transaction.atomic
def delete_time_entry(entry: TimeEntry, *, user) -> None:
    work_order = entry.work_order
    ensure_editable(work_order)
    if entry.is_running:
        raise BusinessRuleError(_("Arrêtez d'abord le chronomètre."), code="running")
    _check_employee(work_order, user, entry.employee)
    _check_week(entry.employee, entry.started_at)
    entry.delete()
    costs.refresh(work_order)


def running_timer_guard(work_order, from_state) -> list[str]:
    if work_order.time_entries.filter(ended_at__isnull=True).exists():
        return [_("Un chronomètre est en cours : arrêtez-le avant de terminer.")]
    return []
