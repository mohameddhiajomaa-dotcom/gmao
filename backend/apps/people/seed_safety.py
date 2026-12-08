"""Lot 23.1 (E78) : sécurité du personnel dans le jeu de démonstration, en deux temps.

1. `seed_safety_inductions` (avant le planning du lot 17, qui affecte aussi les sous-traitants :
   la règle 14 l'exige) : un accueil sécurité valide sur son site pour chaque personne active.
2. `seed_safety` (à la fin du jeu) : dotations EPI de l'équipe de maintenance (dont une en retard
   et deux à renouveler sous 30 jours), profils des deux sous-traitants ; l'accueil de Chokri
   Mabrouk (Sousse) a expiré et son plan de prévention finit bientôt : l'affecter est refusé.
Rejouables : rien n'est refait si les données existent."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.models import LookupValue, Organisation
from apps.people.models import (
    Employee,
    EmployeeStatus,
    ExternalWorkerProfile,
    PpeIssue,
    SafetyInduction,
)
from apps.people.services.certifications import _add_months

MAINTENANCE_TITLES = ("TECH", "CHEF", "RESP", "METH")
# (code de l'EPI, taille, mois depuis la remise)
KIT = (("CHAUSSURES", "42", 7), ("GANTS", "9", 5), ("CASQUE", "", 9), ("LUNETTES", "", 3))


def seed_safety_inductions(org: Organisation) -> str:
    if SafetyInduction.objects.filter(employee__organisation=org).exists():
        return "accueils sécurité : déjà présents"
    today = timezone.localdate()
    count = 0
    with transaction.atomic():
        people = Employee.objects.filter(organisation=org, status=EmployeeStatus.ACTIVE).order_by(
            "employee_number"
        )
        for index, person in enumerate(people):
            done = today - timedelta(days=40 + (index * 23) % 280)
            SafetyInduction.objects.create(
                employee=person,
                site_id=person.site_id,
                completed_on=done,
                valid_until=_add_months(done, 12),
            )
            count += 1
    return f"accueils sécurité : {count}"


def seed_safety(org: Organisation) -> str:
    if PpeIssue.objects.filter(employee__organisation=org).exists():
        return "EPI : déjà présents"
    with transaction.atomic():
        return _seed(org)


def _seed(org: Organisation) -> str:
    today = timezone.localdate()
    types = {
        value.code: value for value in LookupValue.objects.filter(organisation=org, domain="ppe")
    }
    staff = list(
        Employee.objects.filter(
            organisation=org,
            status=EmployeeStatus.ACTIVE,
            job_title__code__in=MAINTENANCE_TITLES,
        ).order_by("employee_number")
    )
    issues = 0
    for index, person in enumerate(staff):
        for code, size, months in KIT:
            kind = types.get(code)
            if kind is None:
                continue
            issued = _add_months(today, -months)
            due = _add_months(issued, 12)
            if index == 0 and code == "CASQUE":
                issued = _add_months(today, -12) - timedelta(days=10)
                due = today - timedelta(days=10)  # en retard
            elif index in (1, 2) and code == "GANTS":
                issued = _add_months(today, -12) + timedelta(days=12 + index * 6)
                due = today + timedelta(days=12 + index * 6)  # sous 30 jours
            PpeIssue.objects.create(
                employee=person,
                ppe_type=kind,
                size=size,
                issued_on=issued,
                renewal_due_on=due,
            )
            issues += 1
    externals = {
        person.employee_number: person
        for person in Employee.objects.filter(
            organisation=org, employee_number__in=("M0024", "M0025")
        )
    }
    tarek = externals.get("M0024")
    if tarek is not None:
        ExternalWorkerProfile.objects.update_or_create(
            employee=tarek,
            defaults={
                "prevention_plan_ref": "PP-2026-021",
                "prevention_plan_valid_until": today + timedelta(days=120),
                "intervention_start": today - timedelta(days=60),
                "intervention_end": today + timedelta(days=120),
                "access_badge": "EXT-SFX-024",
            },
        )
    chokri = externals.get("M0025")
    if chokri is not None:
        ExternalWorkerProfile.objects.update_or_create(
            employee=chokri,
            defaults={
                "prevention_plan_ref": "PP-2026-027",
                "prevention_plan_valid_until": today + timedelta(days=12),
                "intervention_start": today - timedelta(days=30),
                "intervention_end": today + timedelta(days=60),
                "access_badge": "EXT-SOU-025",
            },
        )
        # Accueil expiré : la règle 14 refuse toute nouvelle affectation.
        expired_on = today - timedelta(days=35)
        updated = SafetyInduction.objects.filter(employee=chokri).update(
            completed_on=_add_months(expired_on, -12), valid_until=expired_on
        )
        if not updated:
            SafetyInduction.objects.create(
                employee=chokri,
                site_id=chokri.site_id,
                completed_on=_add_months(expired_on, -12),
                valid_until=expired_on,
            )
    return f"EPI : {issues} dotations, {len(externals)} profils externes"
