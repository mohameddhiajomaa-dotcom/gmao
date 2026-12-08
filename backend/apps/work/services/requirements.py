"""Exigences d'un OT et contrôle de l'affectation (lot 14.2, règle 13).

Habilitations requises (valides à la date du créneau), compétences requises (niveau minimum),
formation « Autorisé » sur la machine de l'OT. Mode de l'organisation :
`settings["certification_control"]` = `BLOCK` (défaut) ou `WARN`."""

from datetime import date

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.people.models import EmployeeSkill
from apps.people.services import certifications, skills
from apps.work.models import WorkOrder, WorkOrderRequiredSkill
from apps.work.selectors import machine_of
from apps.work.services.orders import ensure_editable

BLOCK = "BLOCK"
WARN = "WARN"
MODES = (BLOCK, WARN)
# Règle 14 (lot 23.1) : refus absolu, quel que soit le mode et même avec un motif de forçage.
BLOCKING_KINDS = ("INDUCTION",)


def control_mode(organisation) -> str:
    mode = (organisation.settings or {}).get("certification_control", BLOCK)
    return mode if mode in MODES else BLOCK


@transaction.atomic
def set_requirements(
    work_order: WorkOrder, *, user, certification_types, skills, machine_qualification: bool
) -> WorkOrder:
    """Remplace les exigences de l'OT ; `skills` : liste de (compétence, niveau minimum)."""
    ensure_editable(work_order)
    errors: dict[str, list[str]] = {}
    organisation_id = work_order.organisation_id
    if any(row.organisation_id != organisation_id for row in certification_types):
        errors["certification_types"] = [_("Type d'habilitation inconnu.")]
    if any(skill.organisation_id != organisation_id for skill, _level in skills):
        errors["skills"] = [_("Compétence inconnue.")]
    if any(level not in (1, 2, 3, 4) for _skill, level in skills):
        errors["skills"] = [_("Le niveau minimum va de 1 à 4.")]
    if errors:
        raise ValidationError(errors)
    work_order.required_certifications.set(certification_types)
    work_order.required_skills.all().delete()
    for skill, level in skills:
        WorkOrderRequiredSkill.objects.create(
            work_order=work_order, skill=skill, min_level=level, created_by=user, updated_by=user
        )
    work_order.requires_machine_qualification = bool(machine_qualification)
    work_order.updated_by = user
    work_order.save(update_fields=["requires_machine_qualification", "updated_by", "updated_at"])
    recheck_assignments(work_order)
    return work_order


def recheck_assignments(work_order: WorkOrder) -> None:
    """Exigences changées : les affectations déjà faites sont recontrôlées ; un manque devient un
    avertissement (pas de refus a posteriori ; un forçage motivé reste forcé). Audit, défaut 121."""
    from django.utils import timezone

    for assignment in work_order.assignments.exclude(employee__isnull=True).select_related(
        "employee"
    ):
        moment = assignment.scheduled_start or timezone.now()
        issues = check_assignment(
            work_order, assignment.employee, timezone.localtime(moment).date()
        )
        if issues == list(assignment.checks or []):
            continue
        assignment.checks = issues
        if not issues:
            assignment.check_result = "OK"
        elif assignment.check_result != "OVERRIDDEN":
            assignment.check_result = "WARNING"
        assignment.save(update_fields=["checks", "check_result", "updated_at"])


def check_assignment(work_order: WorkOrder, employee, on: date) -> list[str]:
    """Manques de `employee` au regard des exigences de l'OT, à la date `on`."""
    return [message for _kind, message in check_assignment_detailed(work_order, employee, on)]


def check_assignment_detailed(work_order: WorkOrder, employee, on: date) -> list[tuple[str, str]]:
    """Mêmes manques, avec leur nature : `CERTIFICATION`, `SKILL` ou `QUALIFICATION` (lot 17) ;
    pour un intervenant externe (lot 23.1) : `INDUCTION` (règle 14, bloquant), `PERIOD` et
    `PREVENTION_PLAN` (comme la règle 13)."""
    from apps.people.services import safety

    issues: list[tuple[str, str]] = list(safety.external_issues(employee, work_order.site_id, on))
    name = employee.full_name
    day = on.strftime("%d/%m/%Y")
    for cert_type in work_order.required_certifications.all():
        if not certifications.valid_on(employee, cert_type, on):
            issues.append(
                (
                    "CERTIFICATION",
                    _("%(name)s : habilitation %(code)s absente ou expirée au %(date)s")
                    % {"name": name, "code": cert_type.code, "date": day},
                )
            )
    required = list(work_order.required_skills.select_related("skill"))
    if required:
        levels = dict(
            EmployeeSkill.objects.filter(
                employee=employee, skill_id__in=[row.skill_id for row in required]
            ).values_list("skill_id", "level")
        )
        for row in required:
            level = levels.get(row.skill_id, 0)
            if level < row.min_level:
                issues.append(
                    (
                        "SKILL",
                        _("%(name)s : %(skill)s niveau %(level)s, %(min)s exigé")
                        % {
                            "name": name,
                            "skill": row.skill.name,
                            "level": level,
                            "min": row.min_level,
                        },
                    )
                )
    if work_order.requires_machine_qualification:
        machine = machine_of(work_order.asset)
        if machine is not None and not skills.qualified_on(employee, machine, on):
            issues.append(
                (
                    "QUALIFICATION",
                    _("%(name)s : pas autorisé sur %(code)s")
                    % {"name": name, "code": machine.code},
                )
            )
    return issues
