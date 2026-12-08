"""Checklist d'un OT (SPEC 6) : tâches ordonnées ; résultat OK, NOK, sans objet, ou valeur mesurée
(hors de l'intervalle attendu : NOK automatique). Résultats saisis en « En cours » (E32)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils.translation import gettext as _

from apps.common import clock
from apps.common.exceptions import BusinessRuleError
from apps.work.models import BaseState, TaskResult, TaskResultType, WorkOrderTask
from apps.work.services.orders import ensure_editable

DEFINITION_FIELDS = {"description", "result_type", "unit", "expected_min", "expected_max"}


def _validate(task: WorkOrderTask) -> None:
    errors: dict[str, list[str]] = {}
    if not (task.description or "").strip():
        errors["description"] = [_("Ce champ est obligatoire.")]
    if task.result_type != TaskResultType.MEASURE:
        task.unit = None
        task.expected_min = None
        task.expected_max = None
    elif (
        task.expected_min is not None
        and task.expected_max is not None
        and task.expected_max < task.expected_min
    ):
        errors["expected_max"] = [_("Le maximum doit être supérieur ou égal au minimum.")]
    if task.unit_id is not None and task.unit.organisation_id != task.work_order.organisation_id:
        errors["unit"] = [_("Unité inconnue.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_task(
    work_order,
    *,
    user,
    description: str,
    result_type: str = TaskResultType.CHECK,
    unit=None,
    expected_min=None,
    expected_max=None,
) -> WorkOrderTask:
    ensure_editable(work_order)
    last = work_order.tasks.aggregate(last=Max("sequence"))["last"] or 0
    task = WorkOrderTask(
        work_order=work_order,
        sequence=last + 1,
        description=(description or "").strip(),
        result_type=result_type,
        unit=unit,
        expected_min=expected_min,
        expected_max=expected_max,
        created_by=user,
        updated_by=user,
    )
    _validate(task)
    task.save()
    return task


@transaction.atomic
def update_task(task: WorkOrderTask, *, user, **changes) -> WorkOrderTask:
    ensure_editable(task.work_order)
    unknown = set(changes) - DEFINITION_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    for field, value in changes.items():
        setattr(task, field, value.strip() if field == "description" else value)
    _validate(task)
    task.updated_by = user
    task.save()
    return task


@transaction.atomic
def reorder_tasks(work_order, ordered_ids, *, user) -> None:
    ensure_editable(work_order)
    rows = {task.pk: task for task in work_order.tasks.select_for_update()}
    if set(rows) != set(ordered_ids) or len(ordered_ids) != len(rows):
        raise ValidationError({"ids": [_("Donnez toutes les tâches de l'OT, une seule fois.")]})
    for sequence, pk in enumerate(ordered_ids, start=1):
        task = rows[pk]
        if task.sequence != sequence:
            task.sequence = sequence
            task.updated_by = user
            task.save(update_fields=["sequence", "updated_by", "updated_at"])


@transaction.atomic
def delete_task(task: WorkOrderTask, *, user) -> None:
    ensure_editable(task.work_order)
    if task.result:
        raise BusinessRuleError(_("Effacez d'abord le résultat de cette tâche."), code="has_result")
    task.delete()


def _ensure_in_progress(work_order) -> None:
    ensure_editable(work_order)
    if work_order.base_state != BaseState.IN_PROGRESS:
        raise BusinessRuleError(
            _("Démarrez l'OT pour saisir les résultats."), code="not_in_progress"
        )


@transaction.atomic
def record_result(
    task: WorkOrderTask, *, user, result=None, measured_value=None, comment: str = ""
) -> WorkOrderTask:
    _ensure_in_progress(task.work_order)
    comment = (comment or "").strip()
    errors: dict[str, list[str]] = {}
    if result == TaskResult.NA:
        measured_value = None
    elif task.result_type == TaskResultType.MEASURE:
        if measured_value is None:
            errors["measured_value"] = [_("Saisissez la valeur mesurée.")]
        else:
            task.measured_value = measured_value
            result = TaskResult.NOK if task.is_out_of_range else TaskResult.OK
    elif task.result_type == TaskResultType.TEXT:
        if not comment:
            errors["comment"] = [_("Saisissez l'observation.")]
        result = TaskResult.OK
    elif result not in (TaskResult.OK, TaskResult.NOK):
        errors["result"] = [_("Choisissez OK, NOK ou Sans objet.")]
    if errors:
        raise ValidationError(errors)
    task.result = result
    task.measured_value = measured_value
    task.comment = comment
    task.done_by = user
    task.done_at = clock.now()
    task.updated_by = user
    task.save()
    return task


@transaction.atomic
def clear_result(task: WorkOrderTask, *, user) -> WorkOrderTask:
    _ensure_in_progress(task.work_order)
    task.result = ""
    task.measured_value = None
    task.comment = ""
    task.done_by = None
    task.done_at = None
    task.updated_by = user
    task.save()
    return task
