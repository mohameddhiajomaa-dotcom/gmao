"""Services, fonctions et métiers : référentiels de l'organisation (lot 5.1)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.people.models import Department, JobTitle, Trade


def _check_code(instance, model) -> dict[str, list[str]]:
    instance.code = (instance.code or "").strip()
    instance.name = (instance.name or "").strip()
    duplicate = model.objects.filter(
        organisation_id=instance.organisation_id, code__iexact=instance.code
    )
    if not instance._state.adding:
        duplicate = duplicate.exclude(pk=instance.pk)
    return {"code": [_("Ce code existe déjà.")]} if duplicate.exists() else {}


def _loop_message() -> str:
    return _("Un service ne peut pas être placé sous lui-même ou sous l'un de ses sous-services.")


def _descendant_ids(department: Department) -> set:
    found, frontier = {department.pk}, {department.pk}
    while frontier:
        frontier = (
            set(Department.objects.filter(parent_id__in=frontier).values_list("id", flat=True))
            - found
        )
        found |= frontier
    return found


@transaction.atomic
def save_department(department: Department, *, actor=None) -> Department:
    errors = _check_code(department, Department)
    parent = department.parent
    if parent is not None:
        if parent.organisation_id != department.organisation_id:
            errors["parent"] = [_("Choisissez un service de l'organisation.")]
        elif department.pk and parent.pk in _descendant_ids(department):
            errors["parent"] = [_loop_message()]
    if (
        department.site is not None
        and department.site.organisation_id != department.organisation_id
    ):
        errors["site"] = [_("Choisissez un site de l'organisation.")]
    if (
        department.head is not None
        and department.head.organisation_id != department.organisation_id
    ):
        errors["head"] = [_("Valeur d'une autre organisation.")]
    if errors:
        raise ValidationError(errors)
    if actor is not None:
        department.updated_by = actor
        if department._state.adding:
            department.created_by = actor
    department.save()
    return department


@transaction.atomic
def delete_department(department: Department, *, actor=None) -> None:
    if department.children.filter(deleted_at__isnull=True).exists():
        raise BusinessRuleError(_("Supprimez d'abord les sous-services."), code="has_children")
    count = department.employees.filter(deleted_at__isnull=True).count()
    if count:
        raise BusinessRuleError(
            _("%(count)s personne(s) y sont rattachées.") % {"count": count}, code="in_use"
        )
    department.delete(user=actor)


def _save_simple(instance, model, actor):
    errors = _check_code(instance, model)
    if errors:
        raise ValidationError(errors)
    if actor is not None:
        instance.updated_by = actor
        if instance._state.adding:
            instance.created_by = actor
    instance.save()
    return instance


@transaction.atomic
def save_job_title(job_title: JobTitle, *, actor=None) -> JobTitle:
    return _save_simple(job_title, JobTitle, actor)


@transaction.atomic
def delete_job_title(job_title: JobTitle, *, actor=None) -> None:
    count = job_title.employees.filter(deleted_at__isnull=True).count()
    if count:
        raise BusinessRuleError(
            _("%(count)s personne(s) ont cette fonction.") % {"count": count}, code="in_use"
        )
    job_title.delete(user=actor)


@transaction.atomic
def save_trade(trade: Trade, *, actor=None) -> Trade:
    return _save_simple(trade, Trade, actor)


@transaction.atomic
def delete_trade(trade: Trade, *, actor=None) -> None:
    used = trade.employee_trades.filter(employee__deleted_at__isnull=True).exists()
    if used or trade.teams.filter(deleted_at__isnull=True).exists():
        raise BusinessRuleError(
            _("Ce métier est utilisé par du personnel ou une équipe."), code="in_use"
        )
    trade.delete(user=actor)
