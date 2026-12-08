"""Coûts horaires datés (D25) : coût standard par métier et catégorie, taux individuels.

Règle des périodes : un nouveau taux ferme la période ouverte précédente la veille de sa date
d'effet ; tout autre chevauchement est refusé (E31).

Taux appliqué aux heures d'OT (E56) : taux individuel, sinon coût standard. Chaque changement de
taux est signalé aux écouteurs (`register_rate_listener`) : `work` revalorise les pointages de la
période ; `people` n'importe pas `work`."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils.translation import gettext as _

from apps.people.models import EmployeeCategory, EmployeeRate, LaborRate, RateBasis, RateSource

EDITABLE_FIELDS = {"hourly_cost", "source", "external_ref"}


@dataclass(frozen=True)
class RateChange:
    """Période touchée par un changement de taux : d'une personne, ou d'un métier et d'une
    catégorie (coût standard). `end` vide = sans fin."""

    start: date
    end: date | None
    employee_id: object = None
    trade_id: object = None
    category: str | None = None


RateListener = Callable[[RateChange], None]
_listeners: list[RateListener] = []


def register_rate_listener(listener: RateListener) -> None:
    if listener not in _listeners:
        _listeners.append(listener)


def _changed(rate, start: date | None = None, end: date | None = None) -> None:
    start = start or rate.valid_from
    if isinstance(rate, EmployeeRate):
        change = RateChange(start=start, end=end, employee_id=rate.employee_id)
    else:
        change = RateChange(start=start, end=end, trade_id=rate.trade_id, category=rate.category)
    for listener in _listeners:
        listener(change)


def _period_taken() -> str:
    return _("Une période existe déjà à cette date.")


def _check_cost(hourly_cost, errors: dict) -> None:
    if hourly_cost is None or Decimal(hourly_cost) <= 0:
        errors["hourly_cost"] = [_("Le coût horaire doit être supérieur à zéro.")]


def _add(model, scope: dict, *, hourly_cost, valid_from: date, source, external_ref, actor):
    errors: dict[str, list[str]] = {}
    _check_cost(hourly_cost, errors)
    if source not in RateSource.values:
        errors["source"] = [_("Source inconnue.")]
    siblings = model.objects.select_for_update().filter(**scope)
    later = siblings.filter(valid_from__gte=valid_from).exists()
    inside_closed = siblings.filter(
        valid_from__lt=valid_from, valid_to__isnull=False, valid_to__gte=valid_from
    ).exists()
    if later or inside_closed:
        errors["valid_from"] = [_period_taken()]
    if errors:
        raise ValidationError(errors)
    previous = siblings.filter(valid_from__lt=valid_from, valid_to__isnull=True).first()
    if previous is not None:
        previous.valid_to = valid_from - timedelta(days=1)
        previous.updated_by = actor
        previous.save()
    rate = model.objects.create(
        **scope,
        hourly_cost=hourly_cost,
        valid_from=valid_from,
        source=source,
        external_ref=external_ref,
        created_by=actor,
        updated_by=actor,
    )
    _changed(rate)
    return rate


def _update(rate, actor, changes: dict):
    for field in changes:
        if field not in EDITABLE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
    errors: dict[str, list[str]] = {}
    if "hourly_cost" in changes:
        _check_cost(changes["hourly_cost"], errors)
    if "source" in changes and changes["source"] not in RateSource.values:
        errors["source"] = [_("Source inconnue.")]
    if errors:
        raise ValidationError(errors)
    for field, value in changes.items():
        setattr(rate, field, value)
    rate.updated_by = actor
    rate.save()
    if "hourly_cost" in changes:
        _changed(rate, end=rate.valid_to)
    return rate


def _delete(rate, scope: dict) -> None:
    """La période précédente, fermée par ce taux, reprend sa place (jusqu'à sa fin à lui)."""
    model = type(rate)
    previous = (
        model.objects.select_for_update()
        .filter(**scope, valid_to=rate.valid_from - timedelta(days=1))
        .first()
    )
    end = rate.valid_to
    start = rate.valid_from
    rate.delete()
    if previous is not None:
        previous.valid_to = end
        previous.save()
    _changed(rate, start=start, end=end)


def _labor_scope(rate: LaborRate) -> dict:
    return {"trade": rate.trade, "category": rate.category}


@transaction.atomic
def add_labor_rate(
    *,
    organisation,
    trade,
    category: str,
    hourly_cost,
    valid_from: date,
    source: str = RateSource.MANUAL,
    external_ref: str = "",
    actor=None,
) -> LaborRate:
    errors: dict[str, list[str]] = {}
    if trade.organisation_id != organisation.pk:
        errors["trade"] = [_("Valeur d'une autre organisation.")]
    if category not in EmployeeCategory.values:
        errors["category"] = [_("Catégorie inconnue.")]
    if errors:
        raise ValidationError(errors)
    return _add(
        LaborRate,
        {"organisation": organisation, "trade": trade, "category": category},
        hourly_cost=hourly_cost,
        valid_from=valid_from,
        source=source,
        external_ref=external_ref,
        actor=actor,
    )


@transaction.atomic
def update_labor_rate(rate: LaborRate, *, actor=None, **changes) -> LaborRate:
    """Coût, source, référence ; les dates ne changent pas (supprimer puis ressaisir)."""
    return _update(rate, actor, changes)


@transaction.atomic
def delete_labor_rate(rate: LaborRate, *, actor=None) -> None:
    _delete(rate, _labor_scope(rate))


@transaction.atomic
def add_employee_rate(
    employee,
    *,
    hourly_cost,
    valid_from: date,
    source: str = RateSource.MANUAL,
    external_ref: str = "",
    actor=None,
) -> EmployeeRate:
    """Taux individuel (administrateur) ; mêmes règles de période que le coût standard."""
    return _add(
        EmployeeRate,
        {"employee": employee},
        hourly_cost=hourly_cost,
        valid_from=valid_from,
        source=source,
        external_ref=external_ref,
        actor=actor,
    )


@transaction.atomic
def update_employee_rate(rate: EmployeeRate, *, actor=None, **changes) -> EmployeeRate:
    return _update(rate, actor, changes)


@transaction.atomic
def delete_employee_rate(rate: EmployeeRate, *, actor=None) -> None:
    _delete(rate, {"employee": rate.employee})


def covering(queryset, on: date):
    return queryset.filter(valid_from__lte=on).filter(
        Q(valid_to__isnull=True) | Q(valid_to__gte=on)
    )


def rate_on(trade, category: str, on: date) -> LaborRate | None:
    return covering(LaborRate.objects.filter(trade=trade, category=category), on).first()


def standard_cost(employee, on: date) -> Decimal | None:
    """Coût standard d'une personne à une date : taux de son métier principal et de sa
    catégorie (E31). `None` sans métier ou sans taux : le lot 6 affiche « coût non défini »."""
    primary = next((row for row in employee.trades.all() if row.is_primary), None)
    if primary is None:
        return None
    rate = rate_on(primary.trade_id, employee.category, on)
    return rate.hourly_cost if rate else None


def individual_rate(employee, on: date) -> EmployeeRate | None:
    return covering(EmployeeRate.objects.filter(employee=employee), on).first()


def applicable_rate(employee, on: date) -> tuple[Decimal | None, str]:
    """Taux appliqué aux heures d'une personne à une date (E56) : taux individuel, sinon coût
    standard de son métier principal et de sa catégorie, sinon aucun."""
    rate = individual_rate(employee, on)
    if rate is not None:
        return rate.hourly_cost, RateBasis.INDIVIDUAL
    cost = standard_cost(employee, on)
    if cost is not None:
        return cost, RateBasis.STANDARD
    return None, RateBasis.NONE
