"""Astreintes (lot 13.2, SPEC 9.2) : planning tournant par site, une personne à la fois.

Un tour commence à 8 h (heure du site) et dure `days` jours ; la génération enchaîne les
personnes dans l'ordre donné. La personne d'astreinte en cours sert la règle 16."""

from datetime import date, datetime, time, timedelta

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.people.models import Employee, EmployeeStatus, OnCallShift
from apps.people.services.availability import site_zone

HANDOVER = time(8)


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


def _overlaps(site_id, start, end, exclude=None):
    rows = OnCallShift.objects.filter(site_id=site_id, starts_at__lt=end, ends_at__gt=start)
    if exclude is not None:
        rows = rows.exclude(pk=exclude)
    return rows.exists()


def _check(shift: OnCallShift) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {}
    employee = shift.employee
    if employee.site_id != shift.site_id or employee.status != EmployeeStatus.ACTIVE:
        errors["employee"] = [_("Choisissez une personne active du site.")]
    if shift.team_id is not None and shift.team.site_id != shift.site_id:
        errors["team"] = [_("Choisissez une équipe du site.")]
    if shift.starts_at is None or shift.ends_at is None or shift.ends_at <= shift.starts_at:
        errors["ends_at"] = [_("La fin doit suivre le début.")]
    elif _overlaps(shift.site_id, shift.starts_at, shift.ends_at, exclude=shift.pk):
        errors["starts_at"] = [_("Une astreinte couvre déjà cette période sur ce site.")]
    return errors


@transaction.atomic
def save_on_call(shift: OnCallShift, *, actor=None) -> OnCallShift:
    shift.contact_phone = (shift.contact_phone or "").strip()
    errors = _check(shift)
    if errors:
        raise ValidationError(errors)
    _stamp(shift, actor)
    shift.save()
    return shift


@transaction.atomic
def delete_on_call(shift: OnCallShift, *, actor=None) -> None:
    shift.delete()


@transaction.atomic
def generate(
    site,
    *,
    employees: list[Employee],
    start: date,
    days: int = 7,
    turns: int,
    actor=None,
) -> list[OnCallShift]:
    """Planning tournant : tour k = `employees[k % n]`, de `start + k×days` à 8 h. Tout ou rien."""
    if not employees:
        raise ValidationError({"employees": [_("Choisissez au moins une personne.")]})
    if not 1 <= days <= 31:
        raise ValidationError({"days": [_("Un tour dure de 1 à 31 jours.")]})
    if not 1 <= turns <= 104:
        raise ValidationError({"turns": [_("De 1 à 104 tours.")]})
    zone = site_zone(site)
    shifts = []
    for index in range(turns):
        first = start + timedelta(days=index * days)
        employee = employees[index % len(employees)]
        shifts.append(
            save_on_call(
                OnCallShift(
                    site=site,
                    employee=employee,
                    team=employee.team if employee.team_id else None,
                    starts_at=datetime.combine(first, HANDOVER, tzinfo=zone),
                    ends_at=datetime.combine(first + timedelta(days=days), HANDOVER, tzinfo=zone),
                ),
                actor=actor,
            )
        )
    return shifts


def current(site, at: datetime | None = None) -> OnCallShift | None:
    moment = at or timezone.now()
    return (
        OnCallShift.objects.filter(site_id=site.pk, starts_at__lte=moment, ends_at__gt=moment)
        .select_related("employee", "employee__user", "team")
        .first()
    )
