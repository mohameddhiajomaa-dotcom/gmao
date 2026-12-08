"""Absences et heures supplémentaires (lot 13.1).

Règle 15 : une absence déclarée recalcule la capacité (calculée à la lecture, rien à faire ici)
et signale les OT déjà planifiés sur la période. Les affectations d'OT sont dans `work` :
`people` ne l'importe pas, `work` s'inscrit comme écouteur (`register_absence_listener`)."""

from collections.abc import Callable

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.rbac import has_perm_somewhere, has_site_perm
from apps.people.models import Absence, AbsenceType, Overtime, OvertimeStatus, Team

AbsenceListener = Callable[[Absence, bool], list]
_listeners: list[AbsenceListener] = []


def register_absence_listener(listener: AbsenceListener) -> None:
    if listener not in _listeners:
        _listeners.append(listener)


def _notify_listeners(absence: Absence, removed: bool) -> list:
    touched: list = []
    for listener in _listeners:
        touched.extend(listener(absence, removed) or [])
    return touched


def _leads_team_of(actor, employee) -> bool:
    if employee.team_id is None:
        return False
    return Team.objects.filter(pk=employee.team_id, leader__user=actor).exists()


def _check(actor, employee, perm: str, team_perm: str) -> None:
    """`perm` sur le site de la personne, ou `team_perm` et la personne dans une équipe
    dirigée par `actor`. Pas d'acteur : jeu de démonstration, import."""
    if actor is None:
        return
    if has_site_perm(actor, perm, employee.site_id):
        return
    if has_perm_somewhere(actor, team_perm) and _leads_team_of(actor, employee):
        return
    raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


@transaction.atomic
def save_absence(absence: Absence, *, actor=None) -> tuple[Absence, list]:
    """Enregistre l'absence et retourne les affectations d'OT signalées (règle 15)."""
    action = "add" if absence._state.adding else "change"
    _check(actor, absence.employee, f"people.{action}_absence", "people.manage_team_absence")
    errors: dict[str, list[str]] = {}
    if absence.absence_type not in AbsenceType.values:
        errors["absence_type"] = [_("Type d'absence inconnu.")]
    if absence.starts_at is None or absence.ends_at is None:
        errors["ends_at"] = [_("Indiquez le début et la fin.")]
    elif absence.ends_at <= absence.starts_at:
        errors["ends_at"] = [_("La fin doit suivre le début.")]
    else:
        overlap = Absence.objects.filter(
            employee_id=absence.employee_id,
            starts_at__lt=absence.ends_at,
            ends_at__gt=absence.starts_at,
        )
        if not absence._state.adding:
            overlap = overlap.exclude(pk=absence.pk)
        if overlap.exists():
            errors["starts_at"] = [_("Une absence couvre déjà cette période.")]
    if errors:
        raise ValidationError(errors)
    absence.comment = (absence.comment or "").strip()
    _stamp(absence, actor)
    absence.save()
    return absence, _notify_listeners(absence, False)


@transaction.atomic
def delete_absence(absence: Absence, *, actor=None) -> None:
    _check(actor, absence.employee, "people.delete_absence", "people.manage_team_absence")
    absence.delete(user=actor)
    _notify_listeners(absence, True)


@transaction.atomic
def save_overtime(overtime: Overtime, *, actor=None) -> Overtime:
    adding = overtime._state.adding
    action = "add" if adding else "change"
    _check(actor, overtime.employee, f"people.{action}_overtime", "people.manage_team_overtime")
    if not adding and overtime.status != OvertimeStatus.PENDING:
        raise ValidationError({"status": [_("Ces heures sont déjà décidées.")]})
    errors: dict[str, list[str]] = {}
    if overtime.starts_at is None or overtime.ends_at is None:
        errors["ends_at"] = [_("Indiquez le début et la fin.")]
    elif overtime.ends_at <= overtime.starts_at:
        errors["ends_at"] = [_("La fin doit suivre le début.")]
    if errors:
        raise ValidationError(errors)
    if adding:
        overtime.status = OvertimeStatus.PENDING
        overtime.decided_by = None
        overtime.decided_at = None
    overtime.reason = (overtime.reason or "").strip()
    _stamp(overtime, actor)
    overtime.save()
    return overtime


@transaction.atomic
def delete_overtime(overtime: Overtime, *, actor=None) -> None:
    _check(actor, overtime.employee, "people.delete_overtime", "people.manage_team_overtime")
    overtime.delete()


@transaction.atomic
def decide_overtime(overtime: Overtime, *, actor, approve: bool) -> Overtime:
    if actor is not None and not has_site_perm(
        actor, "people.approve_overtime", overtime.employee.site_id
    ):
        raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))
    overtime = Overtime.objects.select_for_update().get(pk=overtime.pk)
    if overtime.status != OvertimeStatus.PENDING:
        raise ValidationError({"status": [_("Ces heures sont déjà décidées.")]})
    overtime.status = OvertimeStatus.APPROVED if approve else OvertimeStatus.REJECTED
    overtime.decided_by = actor
    overtime.decided_at = timezone.now()
    _stamp(overtime, actor)
    overtime.save()
    return overtime
