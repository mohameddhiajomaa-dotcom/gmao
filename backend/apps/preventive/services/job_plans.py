"""Gammes de maintenance (lot 16.1) : tâches, kit de pièces, compétences requises.

Les lignes sont remplacées à chaque enregistrement ; une gamme obsolète ne se modifie plus ; la
durée estimée est la somme des tâches (× effectif) si elle n'est pas saisie."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.preventive.models import (
    JobPlan,
    JobPlanPart,
    JobPlanSkill,
    JobPlanStatus,
    JobPlanTask,
    PMPlanStatus,
)

RESULT_TYPES = ("CHECK", "MEASURE", "TEXT")


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


def _check_lines(plan, tasks, parts, skills) -> dict[str, list[str]]:
    errors: dict[str, list[str]] = {}
    for task in tasks:
        if not (task.get("description") or "").strip():
            errors["tasks"] = [_("Chaque tâche a une description.")]
        if task.get("result_type", "CHECK") not in RESULT_TYPES:
            errors["tasks"] = [_("Type de résultat inconnu.")]
        low, high = task.get("expected_min"), task.get("expected_max")
        if low is not None and high is not None and Decimal(low) > Decimal(high):
            errors["tasks"] = [_("Le minimum d'une mesure dépasse son maximum.")]
        tool = task.get("tool")
        if tool is not None and (
            tool.domain != "tool" or tool.organisation_id != plan.organisation_id
        ):
            errors["tasks"] = [_("Choisissez un outil de la liste « Outillage ».")]
        if task.get("priority") not in (None, 1, 2, 3, 4):
            errors["tasks"] = [_("La priorité d'une action va de 1 à 4.")]
    for part in parts:
        if part["item"].organisation_id != plan.organisation_id or Decimal(part["quantity"]) <= 0:
            errors["parts"] = [_("Article inconnu ou quantité nulle.")]
    if len({part["item"].pk for part in parts}) != len(parts):
        errors["parts"] = [_("Un article apparaît deux fois dans le kit.")]
    for skill in skills:
        if skill["skill"].organisation_id != plan.organisation_id or skill["min_level"] not in (
            1,
            2,
            3,
            4,
        ):
            errors["skills"] = [_("Compétence inconnue ou niveau hors de 1 à 4.")]
    return errors


@transaction.atomic
def save_job_plan(plan: JobPlan, *, tasks: list, parts: list, skills: list, actor=None) -> JobPlan:
    if not plan._state.adding and plan.status == JobPlanStatus.OBSOLETE:
        raise BusinessRuleError(_("Une gamme obsolète ne se modifie plus."), code="obsolete")
    errors: dict[str, list[str]] = {}
    plan.code = (plan.code or "").strip().upper()
    plan.name = (plan.name or "").strip()
    if not plan.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not plan.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    duplicate = JobPlan.objects.filter(organisation_id=plan.organisation_id, code__iexact=plan.code)
    if not plan._state.adding:
        duplicate = duplicate.exclude(pk=plan.pk)
    if plan.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà.")]
    errors.update(_check_lines(plan, tasks, parts, skills))
    if errors:
        raise ValidationError(errors)
    total = sum(
        (Decimal(task.get("duration_hours") or 0) * (task.get("headcount") or 1) for task in tasks),
        Decimal(0),
    )
    plan.estimated_hours = total
    _stamp(plan, actor)
    plan.save()
    plan.tasks.all().delete()
    plan.parts.all().delete()
    plan.skills.all().delete()
    for sequence, task in enumerate(tasks, start=1):
        JobPlanTask.objects.create(
            job_plan=plan,
            sequence=sequence,
            description=task["description"].strip(),
            duration_hours=task.get("duration_hours") or 0,
            trade=task.get("trade"),
            headcount=task.get("headcount") or 1,
            result_type=task.get("result_type") or "CHECK",
            unit=task.get("unit"),
            expected_min=task.get("expected_min"),
            expected_max=task.get("expected_max"),
            tool=task.get("tool"),
            priority=task.get("priority"),
        )
    for part in parts:
        JobPlanPart.objects.create(job_plan=plan, item=part["item"], quantity=part["quantity"])
    for skill in skills:
        JobPlanSkill.objects.create(
            job_plan=plan, skill=skill["skill"], min_level=skill["min_level"]
        )
    return plan


@transaction.atomic
def activate(plan: JobPlan, *, actor=None) -> JobPlan:
    if plan.status == JobPlanStatus.OBSOLETE:
        raise BusinessRuleError(_("Une gamme obsolète ne se réactive pas."), code="obsolete")
    plan.status = JobPlanStatus.ACTIVE
    _stamp(plan, actor)
    plan.save(update_fields=["status", "updated_by", "updated_at"])
    return plan


@transaction.atomic
def make_obsolete(plan: JobPlan, *, actor=None) -> JobPlan:
    if plan.pm_plans.filter(status=PMPlanStatus.ACTIVE).exists():
        raise BusinessRuleError(
            _("Des plans préventifs actifs utilisent cette gamme."), code="in_use"
        )
    plan.status = JobPlanStatus.OBSOLETE
    _stamp(plan, actor)
    plan.save(update_fields=["status", "updated_by", "updated_at"])
    return plan
