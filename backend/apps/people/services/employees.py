"""Fiches du personnel : création, modification, compte lié, désactivation (règle 17).

Dans ces services, `actor` est l'auteur de l'action ; `user` est le compte lié à la fiche.
"""

from collections.abc import Callable, Iterable

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.people.models import Employee, EmployeeStatus, EmployeeTrade, Team

HistoryCheck = Callable[[Employee], str | None]

# Historique enregistré par les apps suivantes (OT, pointages…) : la fiche se désactive.
_history_checks: list[HistoryCheck] = []

EDITABLE_FIELDS = {
    "site",
    "first_name",
    "last_name",
    "job_title",
    "department",
    "manager",
    "team",
    "hire_date",
    "contract_type",
    "category",
    "work_phone",
    "work_email",
    "user",
    "employer_company",
    "external_ref",
}


def register_history_check(check: HistoryCheck) -> None:
    if check not in _history_checks:
        _history_checks.append(check)


def _manages(candidate: Employee | None, employee: Employee) -> bool:
    """Vrai si `employee` est dans la chaîne hiérarchique de `candidate` (lui compris)."""
    seen = set()
    while candidate is not None and candidate.pk not in seen:
        if candidate.pk == employee.pk:
            return True
        seen.add(candidate.pk)
        candidate = candidate.manager
    return False


def _check(employee: Employee) -> None:
    errors: dict[str, list[str]] = {}
    employee.employee_number = (employee.employee_number or "").strip()
    employee.first_name = (employee.first_name or "").strip()
    employee.last_name = (employee.last_name or "").strip()
    organisation_id = employee.organisation_id
    duplicate = Employee.objects.filter(
        organisation_id=organisation_id, employee_number__iexact=employee.employee_number
    )
    if not employee._state.adding:
        duplicate = duplicate.exclude(pk=employee.pk)
    if duplicate.exists():
        errors["employee_number"] = [_("Ce matricule existe déjà.")]
    for field in ("job_title", "department", "employer_company"):
        value = getattr(employee, field)
        if value is not None and value.organisation_id != organisation_id:
            errors[field] = [_("Valeur d'une autre organisation.")]
    manager = employee.manager
    if manager is not None:
        if manager.organisation_id != organisation_id:
            errors["manager"] = [_("Valeur d'une autre organisation.")]
        elif _manages(manager, employee):
            errors["manager"] = [_("Une personne ne peut pas être sous sa propre responsabilité.")]
    if employee.team is not None and employee.team.site_id != employee.site_id:
        errors["team"] = [_("L'équipe doit être sur le site de rattachement.")]
    if employee.is_external and employee.employer_company is None:
        errors["employer_company"] = [_("Indiquez la société du sous-traitant.")]
    elif not employee.is_external and employee.employer_company is not None:
        errors["employer_company"] = [_("Seul un sous-traitant est rattaché à une société.")]
    account = employee.user
    if account is not None:
        if account.organisation_id != organisation_id:
            errors["user"] = [_("Choisissez un compte de l'organisation.")]
        else:
            taken = Employee.all_objects.filter(user=account).exclude(pk=employee.pk)
            if taken.exists():
                errors["user"] = [_("Ce compte est déjà lié à une autre fiche.")]
    if errors:
        raise ValidationError(errors)


def _set_trades(employee: Employee, trades: Iterable, primary_trade) -> None:
    trades = list(dict.fromkeys(trades))
    foreign = [trade for trade in trades if trade.organisation_id != employee.organisation_id]
    if foreign:
        raise ValidationError({"trades": [_("Métier d'une autre organisation.")]})
    if primary_trade is not None and primary_trade not in trades:
        raise ValidationError(
            {"primary_trade": [_("Le métier principal doit être un de ses métiers.")]}
        )
    primary = primary_trade or (trades[0] if trades else None)
    employee.trades.exclude(trade__in=trades).delete()
    for trade in trades:
        EmployeeTrade.objects.update_or_create(
            employee=employee, trade=trade, defaults={"is_primary": trade == primary}
        )


@transaction.atomic
def create_employee(
    *,
    site,
    employee_number: str,
    first_name: str,
    last_name: str,
    trades: Iterable = (),
    primary_trade=None,
    actor=None,
    **fields,
) -> Employee:
    category = fields.pop("category", "") or None
    employee = Employee(
        organisation_id=site.organisation_id,
        site=site,
        employee_number=employee_number,
        first_name=first_name,
        last_name=last_name,
        created_by=actor,
        updated_by=actor,
        **fields,
    )
    if category:
        employee.category = category
    elif employee.job_title is not None:
        employee.category = employee.job_title.default_category
    _check(employee)
    employee.save()
    _set_trades(employee, trades, primary_trade)
    return employee


@transaction.atomic
def update_employee(
    employee: Employee, *, trades=None, primary_trade=None, actor=None, **changes
) -> Employee:
    for field, value in changes.items():
        if field not in EDITABLE_FIELDS:
            raise ValueError(f"Champ non modifiable : {field}")
        setattr(employee, field, value)
    if "category" in changes and not changes["category"]:
        # « Celle de la fonction » : retour à la catégorie par défaut (audit, défaut 44).
        employee.category = employee.job_title.default_category
    if "site" in changes:
        employee.organisation_id = employee.site.organisation_id
    _check(employee)
    employee.updated_by = actor
    employee.save()
    if trades is not None:
        _set_trades(employee, trades, primary_trade)
    elif primary_trade is not None:
        _set_trades(employee, [row.trade for row in employee.trades.all()], primary_trade)
    return employee


@transaction.atomic
def link_user(employee: Employee, account, *, actor=None) -> Employee:
    """Lie la fiche à un compte (`account=None` : délie)."""
    employee.user = account
    _check(employee)
    employee.updated_by = actor
    employee.save()
    return employee


@transaction.atomic
def deactivate(employee: Employee, *, actor=None) -> Employee:
    if employee.status == EmployeeStatus.INACTIVE:
        raise BusinessRuleError(_("Cette personne est déjà inactive."), code="already_inactive")
    return _set_status(employee, EmployeeStatus.INACTIVE, actor)


@transaction.atomic
def reactivate(employee: Employee, *, actor=None) -> Employee:
    if employee.status == EmployeeStatus.ACTIVE:
        raise BusinessRuleError(_("Cette personne est déjà active."), code="already_active")
    return _set_status(employee, EmployeeStatus.ACTIVE, actor)


def _set_status(employee: Employee, status: str, actor) -> Employee:
    employee.status = status
    employee.status_changed_at = timezone.now()
    employee.updated_by = actor
    employee.save()
    return employee


def has_history(employee: Employee) -> bool:
    if employee.user_id is not None:
        return True
    if Employee.objects.filter(manager=employee).exists():
        return True
    if Team.objects.filter(leader=employee).exists():
        return True
    if employee.headed_departments.filter(deleted_at__isnull=True).exists():
        return True
    return any(check(employee) for check in _history_checks)


@transaction.atomic
def delete_employee(employee: Employee, *, actor=None) -> None:
    """Règle 17 : une personne qui a un historique se désactive ; sinon (saisie par erreur),
    la fiche se supprime."""
    if has_history(employee):
        raise BusinessRuleError(
            _("Cette personne a un historique : désactivez-la."), code="has_history"
        )
    employee.delete(user=actor)
