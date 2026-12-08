"""Lot 24.1 (E79) : formations de démonstration, à la fin du jeu.

Budgets de l'année et de la suivante par site ; formations réalisées **sans effet sur la matrice**
(formations générales, ou compétence déjà au niveau visé : la règle 20 laisse le niveau) pour ne
pas changer les besoins des autres jeux ; formations prévues sur les écarts (une à venir, une dont
la date est passée sans être déclarée réalisée) et un recyclage d'habilitation prévu. Rejouable."""

from collections import Counter
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.models import Organisation, Site, User
from apps.core.services.notifications import suppressed
from apps.people.models import (
    Certification,
    CertificationType,
    Employee,
    EmployeeSkill,
    EmployeeStatus,
    Skill,
    Training,
    TrainingBudget,
)
from apps.people.services import skills, trainings

BUDGETS = (Decimal("15000"), Decimal("9000"), Decimal("6000"))


def seed_trainings(org: Organisation) -> str:
    if Training.objects.filter(organisation=org).exists():
        return "formations : déjà présentes"
    with transaction.atomic(), suppressed():
        return _seed(org)


def _staff(site) -> list[Employee]:
    return list(
        Employee.objects.filter(
            site=site,
            status=EmployeeStatus.ACTIVE,
            employer_company__isnull=True,
            job_title__code__in=("TECH", "CHEF"),
        )
        .select_related("job_title")
        .order_by("employee_number")
    )


def _done(site, actor, people, results, **fields) -> Training:
    training = trainings.save_training(Training(site=site, **fields), actor=actor)
    rows = trainings.add_participants(training, people, actor=actor)
    trainings.complete(training, actor=actor)
    for index, row in enumerate(rows):
        result = results[index % len(results)]
        trainings.validate(row, actor=actor, result=result, evaluation=4 - index % 2)
    return training


def _planned(site, actor, people, **fields) -> Training:
    training = trainings.save_training(Training(site=site, **fields), actor=actor)
    trainings.add_participants(training, people, actor=actor)
    return training


def _seed(org: Organisation) -> str:
    today = timezone.localdate()
    users = {user.email: user for user in User.objects.filter(organisation=org)}
    actor = users.get("rh@demo.gmao") or users.get("responsable@demo.gmao")
    sites = list(Site.objects.filter(organisation=org).order_by("code"))
    for index, site in enumerate(sites):
        amount = BUDGETS[min(index, len(BUDGETS) - 1)]
        for year in (today.year, today.year + 1):
            TrainingBudget.objects.create(organisation=org, site=site, year=year, amount=amount)
    main = next((site for site in sites if site.code == "SFX"), sites[0] if sites else None)
    if main is None or actor is None:
        return "formations : site ou compte absent"
    staff = _staff(main)
    created = []
    if len(staff) >= 3:
        created.append(
            _done(
                main,
                actor,
                staff[:3],
                ["PASSED", "PASSED", "ATTENDED"],
                title="Sauveteur secouriste du travail (SST)",
                provider_name="Croissant-Rouge tunisien, Sfax",
                starts_on=today - timedelta(days=120),
                ends_on=today - timedelta(days=119),
                duration_hours=Decimal(14),
                cost=Decimal("1350"),
            )
        )
    other = next((site for site in sites if site != main), None)
    if other is not None and (other_staff := _staff(other)):
        created.append(
            _done(
                other,
                actor,
                other_staff[:3],
                ["ATTENDED"],
                title="Lean maintenance et 5S",
                provider_name="Cabinet Qualitec",
                starts_on=today - timedelta(days=75),
                duration_hours=Decimal(7),
                cost=Decimal("900"),
            )
        )
    # Compétence déjà acquise : « Réussie » ne change rien (règle 20, jamais en baisse).
    held = Counter(
        EmployeeSkill.objects.filter(employee__in=staff, level__gte=3).values_list(
            "skill_id", flat=True
        )
    )
    if held:
        skill_id = held.most_common(1)[0][0]
        holders = [
            row.employee
            for row in EmployeeSkill.objects.filter(
                employee__in=staff, skill_id=skill_id, level__gte=3
            ).select_related("employee")[:3]
        ]
        skill = Skill.objects.get(pk=skill_id) if holders else None
        if skill is not None:
            created.append(
                _done(
                    main,
                    actor,
                    holders,
                    ["PASSED"],
                    title=f"{skill.name} — perfectionnement",
                    provider_name="Centre sectoriel de formation, Sfax",
                    starts_on=today - timedelta(days=40),
                    duration_hours=Decimal(21),
                    cost=Decimal("2100"),
                    skill=skill,
                    target_level=3,
                )
            )
    # Formations prévues sur les écarts de la matrice.
    gaps = skills.skill_gaps(staff)
    by_skill: dict = {}
    for person, missing in gaps:
        for skill, _level, target in missing:
            entry = by_skill.setdefault(skill.pk, {"skill": skill, "people": [], "target": 0})
            entry["people"].append(person)
            entry["target"] = max(entry["target"], target)
    ranked = sorted(by_skill.values(), key=lambda row: -len(row["people"]))
    for entry, days, suffix, cost in zip(
        ranked[:2], (21, -2), ("mise à niveau", "remise à niveau"), ("1800", "1500"), strict=False
    ):
        created.append(
            _planned(
                main,
                actor,
                entry["people"][:4],
                title=f"{entry['skill'].name} — {suffix}",
                provider_name="Centre sectoriel de formation, Sfax",
                starts_on=today + timedelta(days=days),
                duration_hours=Decimal(14),
                cost=Decimal(cost),
                skill=entry["skill"],
                target_level=entry["target"],
            )
        )
    # Recyclage d'une habilitation (prévu : aucun effet avant validation).
    soon = (
        Certification.objects.filter(employee__in=staff, expires_on__isnull=False)
        .select_related("certification_type", "employee")
        .order_by("expires_on")
    )
    first = soon.first()
    if first is not None:
        cert_type: CertificationType = first.certification_type
        people = list({row.employee for row in soon.filter(certification_type=cert_type)[:3]})
        created.append(
            _planned(
                main,
                actor,
                people,
                title=f"Recyclage {cert_type.name}",
                provider_name="APAVE Tunisie",
                starts_on=today + timedelta(days=35),
                duration_hours=Decimal(10.5),
                cost=Decimal("950"),
                certification_type=cert_type,
            )
        )
    return f"formations : {len(created)}"
