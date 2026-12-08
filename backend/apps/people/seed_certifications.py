"""Habilitations, aptitudes médicales et exigences d'OT de démonstration (lot 14.2).

Types de base (NF C 18-510, CACES, hauteur, ATEX, SST, permis de feu) ; habilitations électriques
des électriciens et automaticiens, B0 des mécaniciens, CACES, SST, hauteur ; trois qui expirent
sous 30 jours, trois sous 60, une expirée ; aptitudes médicales (une à renouveler) ; exigences
sur trois OT ouverts (B2V, Variateurs ≥ 3, formation machine). Idempotent ; aucun e-mail."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.models import Organisation, User
from apps.core.services.notifications import suppressed
from apps.people.models import (
    Certification,
    CertificationType,
    Employee,
    EmployeeCategory,
    EmployeeStatus,
    MedicalFitness,
    Skill,
)
from apps.people.services import certifications

# Habilitations « en règle » : (matricule, code).
STEADY = (
    ("M0004", "B2V"),
    ("M0004", "BC"),
    ("M0011", "B1V"),
    ("M0012", "B1V"),
    ("M0013", "B1V"),
    ("M0014", "B1V"),
    ("M0015", "BR"),
    ("M0017", "B1V"),
    ("M0020", "BR"),
    ("M0003", "B0"),
    ("M0006", "B0"),
    ("M0008", "B0"),
    ("M0009", "CACES-R489"),
    ("M0010", "B0"),
    ("M0016", "B0"),
    ("M0005", "SST"),
    ("M0008", "HAUTEUR"),
    ("M0013", "ATEX"),
)
# Habilitations qui arrivent à échéance : (matricule, code, jours avant expiration).
EXPIRING = (
    ("M0012", "BR", 18),
    ("M0007", "HAUTEUR", 25),
    ("M0018", "CACES-R489", 12),
    ("M0011", "BR", 45),
    ("M0006", "SST", 52),
    ("M0016", "SST", 58),
    ("M0013", "BR", -6),
)
FITNESS_DUE = ("M0010", "M0009", "M0007")  # le premier actif : aptitude à renouveler


def _summary(org) -> str:
    rows = Certification.objects.filter(employee__organisation=org)
    today = timezone.localdate()
    due = rows.filter(expires_on__lte=today + timedelta(days=60)).count()
    fitness = MedicalFitness.objects.filter(employee__organisation=org).count()
    return f"habilitations : {rows.count()} habilitations ({due} à renouveler), {fitness} aptitudes"


def _months_before(day, months: int):
    return day - timedelta(days=round(months * 30.44))


@transaction.atomic
def seed_certifications(org: Organisation) -> str:
    if Certification.all_objects.filter(employee__organisation=org).exists():
        return _summary(org)
    today = timezone.localdate()
    manager = User.objects.filter(organisation=org, email="responsable@demo.gmao").first()
    with suppressed():
        certifications.default_types(org)
        types = {row.code: row for row in CertificationType.objects.filter(organisation=org)}
        people = {
            person.employee_number: person
            for person in Employee.objects.filter(organisation=org, status=EmployeeStatus.ACTIVE)
        }
        for index, (number, code) in enumerate(STEADY):
            if number in people and code in types:
                certifications.save_certification(
                    Certification(
                        employee=people[number],
                        certification_type=types[code],
                        obtained_on=today - timedelta(days=30 + 11 * index),
                        issuing_body="APAVE Tunisie" if index % 2 else "Bureau Veritas",
                        number=f"H-{2024 + index % 2}-{index + 101:04d}",
                    )
                )
        for index, (number, code, days) in enumerate(EXPIRING):
            if number in people and code in types:
                expires = today + timedelta(days=days)
                months = types[code].validity_months or 36
                certifications.save_certification(
                    Certification(
                        employee=people[number],
                        certification_type=types[code],
                        obtained_on=_months_before(expires, months),
                        expires_on=expires,
                        issuing_body="APAVE Tunisie",
                        number=f"R-{index + 201:04d}",
                    )
                )
        crew = [
            person
            for person in people.values()
            if person.category in (EmployeeCategory.TECHNICIAN, EmployeeCategory.SUPERVISOR)
        ]
        numbers = {person.employee_number for person in crew}
        due_number = next((number for number in FITNESS_DUE if number in numbers), None)
        for index, person in enumerate(sorted(crew, key=lambda row: row.employee_number)):
            due = person.employee_number == due_number
            MedicalFitness.objects.create(
                employee=person,
                status="FIT_WITH_RESTRICTIONS" if index == 3 else "FIT",
                valid_until=today + timedelta(days=40 if due else 240 + 23 * index),
            )
        _requirements(org, types, manager)
    return _summary(org)


def _requirements(org, types, manager) -> None:
    """Exigences sur trois OT ouverts de Sfax : B2V, Variateurs ≥ 3, formation machine."""
    from apps.work.models import BaseState, WorkOrder
    from apps.work.services import requirements

    open_orders = list(
        WorkOrder.objects.filter(
            organisation=org,
            site__code="SFX",
            base_state__in=(BaseState.APPROVED, BaseState.PLANNED),
            asset__isnull=False,
        ).order_by("code")[:3]
    )
    variators = Skill.objects.filter(organisation=org, code="VAR").first()
    plans = (
        ([types["B2V"]] if "B2V" in types else [], [], False),
        ([], [(variators, 3)] if variators else [], False),
        ([types["BR"]] if "BR" in types else [], [], True),
    )
    for work_order, (cert_types, skill_levels, machine) in zip(open_orders, plans, strict=False):
        requirements.set_requirements(
            work_order,
            user=manager,
            certification_types=cert_types,
            skills=skill_levels,
            machine_qualification=machine,
        )
