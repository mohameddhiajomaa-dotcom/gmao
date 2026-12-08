"""Compétences et formation machine (lot 14.1, SPEC 9.4).

Niveaux écrits par le responsable maintenance (site de la personne) ou par le chef de son équipe ;
formation machine sur une machine (nœud `MACHINE`) du site de la personne."""

from datetime import date

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.common.exceptions import BusinessRuleError
from apps.core.rbac import has_perm_somewhere, has_site_perm
from apps.people.models import (
    Employee,
    EmployeeSkill,
    MachineQualification,
    QualificationLevel,
    Skill,
    TargetSkillLevel,
    Team,
)


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


def _allowed(actor, employee: Employee, perm: str, team_perm: str) -> None:
    if actor is None or has_site_perm(actor, perm, employee.site_id):
        return
    if (
        has_perm_somewhere(actor, team_perm)
        and employee.team_id is not None
        and Team.objects.filter(pk=employee.team_id, leader__user=actor).exists()
    ):
        return
    raise PermissionDenied(_("Vous n'avez pas les droits nécessaires pour cette action."))


@transaction.atomic
def save_skill(skill: Skill, *, actor=None) -> Skill:
    errors: dict[str, list[str]] = {}
    skill.code = (skill.code or "").strip().upper()
    skill.name = (skill.name or "").strip()
    if not skill.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not skill.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    duplicate = Skill.objects.filter(organisation_id=skill.organisation_id, code__iexact=skill.code)
    if not skill._state.adding:
        duplicate = duplicate.exclude(pk=skill.pk)
    if skill.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà.")]
    if skill.trade_id is not None and skill.trade.organisation_id != skill.organisation_id:
        errors["trade"] = [_("Valeur d'une autre organisation.")]
    if errors:
        raise ValidationError(errors)
    _stamp(skill, actor)
    skill.save()
    return skill


@transaction.atomic
def delete_skill(skill: Skill, *, actor=None) -> None:
    if skill.levels.exists():
        raise BusinessRuleError(
            _(
                "Des personnes sont évaluées sur cette compétence : "
                "elle ne peut pas être supprimée."
            ),
            code="in_use",
        )
    skill.targets.all().delete()
    skill.delete(user=actor)


def _check_level(level) -> None:
    if level not in (1, 2, 3, 4):
        raise ValidationError({"level": [_("Le niveau va de 1 à 4.")]})


@transaction.atomic
def set_level(
    employee: Employee, skill: Skill, level, *, actor=None, assessed_on: date | None = None
) -> EmployeeSkill | None:
    """Niveau de `employee` sur `skill` ; `None` efface l'évaluation."""
    _allowed(actor, employee, "people.change_employeeskill", "people.manage_team_skill")
    if skill.organisation_id != employee.organisation_id:
        raise ValidationError({"skill": [_("Compétence inconnue.")]})
    if level is None:
        EmployeeSkill.objects.filter(employee=employee, skill=skill).delete()
        return None
    _check_level(level)
    row = EmployeeSkill.objects.select_for_update().filter(employee=employee, skill=skill).first()
    row = row or EmployeeSkill(employee=employee, skill=skill)
    row.level = level
    row.assessed_on = assessed_on or timezone.localdate()
    row.assessed_by = actor
    _stamp(row, actor)
    row.save()
    return row


@transaction.atomic
def save_target(job_title, skill: Skill, target_level, *, actor=None) -> TargetSkillLevel | None:
    """Niveau cible d'une fonction ; `None` le retire."""
    if job_title.organisation_id != skill.organisation_id:
        raise ValidationError({"skill": [_("Compétence inconnue.")]})
    if target_level is None:
        TargetSkillLevel.objects.filter(job_title=job_title, skill=skill).delete()
        return None
    if target_level not in (1, 2, 3, 4):
        raise ValidationError({"target_level": [_("Le niveau va de 1 à 4.")]})
    row = TargetSkillLevel.objects.filter(job_title=job_title, skill=skill).first()
    row = row or TargetSkillLevel(job_title=job_title, skill=skill)
    row.target_level = target_level
    _stamp(row, actor)
    row.save()
    return row


@transaction.atomic
def save_qualification(qualification: MachineQualification, *, actor=None) -> MachineQualification:
    employee = qualification.employee
    action = "add" if qualification._state.adding else "change"
    _allowed(
        actor,
        employee,
        f"people.{action}_machinequalification",
        "people.manage_team_qualification",
    )
    errors: dict[str, list[str]] = {}
    asset = qualification.asset
    if asset.node_type != "MACHINE" or asset.site_id != employee.site_id:
        errors["asset"] = [_("Choisissez une machine du site de la personne.")]
    if qualification.level not in QualificationLevel.values:
        errors["level"] = [_("Niveau inconnu.")]
    if qualification.trained_on is None:
        errors["trained_on"] = [_("Ce champ est obligatoire.")]
    elif qualification.valid_until and qualification.valid_until < qualification.trained_on:
        errors["valid_until"] = [_("La validité précède la formation.")]
    duplicate = MachineQualification.objects.filter(employee=employee, asset=asset)
    if not qualification._state.adding:
        duplicate = duplicate.exclude(pk=qualification.pk)
    if duplicate.exists():
        errors["asset"] = [_("Cette personne a déjà une formation sur cette machine.")]
    if errors:
        raise ValidationError(errors)
    if (
        qualification.level == QualificationLevel.AUTHORIZED
        and qualification.authorized_by_id is None
    ):
        qualification.authorized_by = actor
    _stamp(qualification, actor)
    qualification.save()
    return qualification


@transaction.atomic
def delete_qualification(qualification: MachineQualification, *, actor=None) -> None:
    _allowed(
        actor,
        qualification.employee,
        "people.delete_machinequalification",
        "people.manage_team_qualification",
    )
    qualification.delete()


def qualified_on(employee: Employee, machine, on: date, *, allow_trained: bool = False) -> bool:
    """Vrai si la personne est autorisée (ou formée si `allow_trained`) sur la machine à `on`."""
    levels = [QualificationLevel.AUTHORIZED]
    if allow_trained:
        levels.append(QualificationLevel.TRAINED)
    return MachineQualification.objects.filter(
        Q(valid_until__isnull=True) | Q(valid_until__gte=on),
        employee=employee,
        asset=machine,
        level__in=levels,
        trained_on__lte=on,
    ).exists()


def skill_gaps(people) -> list[tuple[Employee, list[tuple[Skill, int, int]]]]:
    """Écarts de la matrice (lot 14.1) : pour chaque personne (dans l'ordre reçu) qui a une
    fonction, les compétences sous le niveau cible de sa fonction : (compétence, niveau, cible).
    Seule définition des besoins de formation (widget du lot 14.1, plan du lot 24.1)."""
    people = [person for person in people if person.job_title_id]
    targets: dict = {}
    for row in TargetSkillLevel.objects.filter(
        job_title_id__in={person.job_title_id for person in people}
    ).select_related("skill"):
        targets.setdefault(row.job_title_id, []).append(row)
    levels = {
        (row.employee_id, row.skill_id): row.level
        for row in EmployeeSkill.objects.filter(employee__in=people)
    }
    gaps = []
    for person in people:
        missing = [
            (target.skill, levels.get((person.pk, target.skill_id), 0), target.target_level)
            for target in targets.get(person.job_title_id, [])
            if levels.get((person.pk, target.skill_id), 0) < target.target_level
        ]
        if missing:
            gaps.append((person, missing))
    return gaps
