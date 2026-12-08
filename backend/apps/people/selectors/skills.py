"""Matrice de polyvalence, écarts au niveau cible et compétences critiques à détenteur unique
(lot 14.1, SPEC 9.4). Calculées à la lecture."""

from django.db.models import QuerySet

from apps.people.models import Employee, EmployeeSkill, EmployeeStatus, Skill, TargetSkillLevel

HOLDER_LEVEL = 3  # « autonome » : la compétence est détenue


def _skills(skills: QuerySet) -> list[Skill]:
    return list(skills.select_related("trade").order_by("code"))


def _people(employees: QuerySet) -> list[Employee]:
    return list(
        employees.filter(status=EmployeeStatus.ACTIVE)
        .select_related("team", "job_title")
        .order_by("last_name", "first_name")
    )


def _levels_and_targets(people, skills) -> tuple[dict, dict]:
    skill_ids = [skill.pk for skill in skills]
    levels = {
        (row.employee_id, row.skill_id): row.level
        for row in EmployeeSkill.objects.filter(
            employee__in=[person.pk for person in people], skill_id__in=skill_ids
        )
    }
    targets = {
        (row.job_title_id, row.skill_id): row.target_level
        for row in TargetSkillLevel.objects.filter(
            job_title_id__in={person.job_title_id for person in people if person.job_title_id},
            skill_id__in=skill_ids,
        )
    }
    return levels, targets


def matrix(employees: QuerySet, skills: QuerySet) -> dict:
    """Personnes actives × compétences : niveau et cible de la fonction de chaque personne."""
    skill_rows = _skills(skills)
    people = _people(employees)
    levels, targets = _levels_and_targets(people, skill_rows)
    return {
        "skills": [
            {
                "id": skill.pk,
                "code": skill.code,
                "name": skill.name,
                "trade_code": skill.trade.code if skill.trade_id else "",
                "is_critical": skill.is_critical,
            }
            for skill in skill_rows
        ],
        "rows": [
            {
                "employee": {
                    "id": person.pk,
                    "full_name": person.full_name,
                    "employee_number": person.employee_number,
                    "team_name": person.team.name if person.team_id else "",
                    "job_title_name": person.job_title.name if person.job_title_id else "",
                },
                "cells": [
                    {
                        "skill": skill.pk,
                        "level": levels.get((person.pk, skill.pk)),
                        "target": targets.get((person.job_title_id, skill.pk)),
                    }
                    for skill in skill_rows
                ],
            }
            for person in people
        ],
    }


def gaps(employees: QuerySet, skills: QuerySet) -> list[dict]:
    """Écarts au niveau cible (besoins de formation), du plus grand au plus petit."""
    skill_rows = _skills(skills)
    people = _people(employees)
    levels, targets = _levels_and_targets(people, skill_rows)
    rows = []
    for person in people:
        for skill in skill_rows:
            target = targets.get((person.job_title_id, skill.pk))
            if target is None:
                continue
            level = levels.get((person.pk, skill.pk)) or 0
            if level < target:
                rows.append(
                    {
                        "employee": person,
                        "skill": skill,
                        "level": level or None,
                        "target": target,
                        "gap": target - level,
                    }
                )
    rows.sort(key=lambda row: (-row["gap"], row["employee"].last_name, row["skill"].code))
    return rows


def single_holders(organisation, *, site=None) -> list[dict]:
    """Compétences critiques détenues (niveau 3 ou plus) par une seule personne active, ou
    par personne : risque de perte de savoir-faire."""
    holders = EmployeeSkill.objects.filter(
        skill__organisation=organisation,
        skill__is_critical=True,
        skill__deleted_at__isnull=True,
        level__gte=HOLDER_LEVEL,
        employee__status=EmployeeStatus.ACTIVE,
        employee__deleted_at__isnull=True,
    ).select_related("employee")
    if site is not None:
        holders = holders.filter(employee__site=site)
    by_skill: dict = {}
    for row in holders:
        by_skill.setdefault(row.skill_id, []).append(row.employee)
    critical = Skill.objects.filter(organisation=organisation, is_critical=True).order_by("code")
    return [
        {"skill": skill, "holders": by_skill.get(skill.pk, [])}
        for skill in critical
        if len(by_skill.get(skill.pk, [])) <= 1
    ]
