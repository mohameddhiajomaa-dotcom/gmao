"""Compétences, niveaux, cibles et formations machine de démonstration (lot 14.1).

Une vingtaine de compétences sur les cinq métiers ; niveaux des techniciens et chefs d'équipe
cohérents avec leurs métiers ; cibles des fonctions Technicien et Chef d'équipe ; deux compétences
critiques à détenteur unique (Soudure TIG, Robotique) ; formations sur les premières machines de
chaque site (autorisés, formés, une formation expirée). Idempotent ; aucun e-mail."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.models import Organisation, User
from apps.core.services.notifications import suppressed
from apps.people.models import (
    Employee,
    EmployeeCategory,
    EmployeeSkill,
    EmployeeStatus,
    JobTitle,
    MachineQualification,
    Skill,
    Trade,
)
from apps.people.services import skills

# (code, nom, métier, critique)
SKILLS = (
    ("ALI", "Alignement laser", "MEC", False),
    ("ROUL", "Montage de roulements", "MEC", False),
    ("TRANS", "Transmissions et réducteurs", "MEC", False),
    ("SOUD", "Soudure TIG", "MEC", True),
    ("CABL", "Câblage et armoires", "ELE", False),
    ("MOT", "Moteurs électriques", "ELE", False),
    ("VAR", "Variateurs de vitesse", "ELE", True),
    ("DIAG", "Mesures et diagnostic électrique", "ELE", False),
    ("API", "Automates Siemens S7", "AUT", False),
    ("IHM", "Supervision et IHM", "AUT", False),
    ("ROB", "Robotique", "AUT", True),
    ("CAP", "Capteurs et réseaux de terrain", "AUT", False),
    ("HYDP", "Hydraulique proportionnelle", "HYD", True),
    ("VER", "Vérins et étanchéité", "HYD", False),
    ("PNE", "Pneumatique", "HYD", False),
    ("COMP", "Compresseurs d'air", "UTI", False),
    ("FROID", "Froid industriel", "UTI", False),
    ("VAP", "Chaudières et vapeur", "UTI", False),
)
# Détenteurs imposés des compétences critiques : (code, matricule, niveau).
CRITICAL_HOLDERS = (
    ("SOUD", "M0008", 4),
    ("ROB", "M0011", 3),
    ("VAR", "M0012", 3),
    ("VAR", "M0013", 4),
    ("HYDP", "M0008", 4),
    ("HYDP", "M0018", 3),
)
# Cibles : (fonction, compétence, niveau).
TARGETS = (
    ("TECH", "ROUL", 3),
    ("TECH", "ALI", 2),
    ("TECH", "MOT", 2),
    ("TECH", "PNE", 2),
    ("TECH", "DIAG", 2),
    ("CHEF", "ROUL", 3),
    ("CHEF", "MOT", 3),
    ("CHEF", "API", 2),
    ("CHEF", "DIAG", 3),
)
MACHINES_PER_SITE = 4


def _summary(org) -> str:
    skill_count = Skill.objects.filter(organisation=org).count()
    levels = EmployeeSkill.objects.filter(employee__organisation=org).count()
    qualifications = MachineQualification.objects.filter(employee__organisation=org).count()
    return (
        f"compétences : {skill_count} compétences, {levels} niveaux évalués, "
        f"{qualifications} formations machine"
    )


def _staff(org) -> list[Employee]:
    return list(
        Employee.objects.filter(
            organisation=org,
            status=EmployeeStatus.ACTIVE,
            category__in=(EmployeeCategory.TECHNICIAN, EmployeeCategory.SUPERVISOR),
        )
        .prefetch_related("trades__trade")
        .order_by("employee_number")
    )


@transaction.atomic
def seed_skills(org: Organisation) -> str:
    if Skill.all_objects.filter(organisation=org).exists():
        return _summary(org)
    from apps.assets.models import Asset

    today = timezone.localdate()
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    trades = {trade.code: trade for trade in Trade.objects.filter(organisation=org)}
    with suppressed():
        catalogue = {
            code: skills.save_skill(
                Skill(
                    organisation=org,
                    trade=trades.get(trade),
                    code=code,
                    name=name,
                    is_critical=critical,
                )
            )
            for code, name, trade, critical in SKILLS
        }
        imposed = {(code, number): level for code, number, level in CRITICAL_HOLDERS}
        critical = {code for code, _name, _trade, flag in SKILLS if flag}
        staff = _staff(org)
        for index, person in enumerate(staff):
            person_trades = {row.trade.code for row in person.trades.all()}
            for position, (code, _name, trade, _flag) in enumerate(SKILLS):
                level = imposed.get((code, person.employee_number))
                if level is None:
                    if trade not in person_trades:
                        continue
                    level = 1 + (index + position) % 4
                    if code in critical:
                        level = min(level, 2)  # les détenteurs critiques sont imposés
                assessed = today - timedelta(days=(index * 37 + position * 11) % 330)
                skills.set_level(
                    person, catalogue[code], level, actor=manager, assessed_on=assessed
                )
        titles = {title.code: title for title in JobTitle.objects.filter(organisation=org)}
        for title, code, level in TARGETS:
            if title in titles:
                skills.save_target(titles[title], catalogue[code], level, actor=manager)

        by_site: dict = {}
        for person in staff:
            by_site.setdefault(person.site_id, []).append(person)
        for site_id, people in by_site.items():
            machines = Asset.objects.filter(site_id=site_id, node_type="MACHINE").order_by("code")
            for number, machine in enumerate(machines[:MACHINES_PER_SITE]):
                crew = [people[(number + offset) % len(people)] for offset in range(3)]
                for rank, person in enumerate(dict.fromkeys(crew)):
                    expired = number == 0 and rank == 2
                    skills.save_qualification(
                        MachineQualification(
                            employee=person,
                            asset=machine,
                            level="AUTHORIZED" if rank < 2 else "TRAINED",
                            trained_on=today - timedelta(days=200 + 30 * rank),
                            authorized_by=manager if rank < 2 else None,
                            valid_until=today - timedelta(days=15) if expired else None,
                        ),
                        actor=manager,
                    )
    return _summary(org)
