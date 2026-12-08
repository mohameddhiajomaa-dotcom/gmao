"""Lot 23.2 (E78) : incidents et presque-accidents de démonstration, à la fin du jeu.

Trois déclarations sur des OT correctifs de Sfax : un presque-accident ouvert (récent), un
incident analysé, un presque-accident clos. Déclarés par le technicien, analysés et clos par le
Responsable HSE (à défaut le responsable maintenance). Rejouable."""

from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.models import Organisation, Site, User
from apps.people.models import Employee, EmployeeStatus
from apps.work.models import SafetyIncident, WorkOrder
from apps.work.services import incidents

CASES = (
    (
        "NEAR_MISS",
        "HIGH",
        2,
        "Flexible hydraulique éclaté à 1 m de l'opérateur pendant l'essai sous pression.",
        "Zone balisée, pression coupée, flexible remplacé.",
        None,
    ),
    (
        "INCIDENT",
        "MEDIUM",
        18,
        "Gant entaillé par une arête vive en démontant un carter (sans blessure).",
        "Démontage arrêté, gants remplacés, arêtes protégées.",
        ("Gants inadaptés au démontage des carters", "Gants anti-coupure niveau D au kit OT"),
    ),
    (
        "NEAR_MISS",
        "LOW",
        45,
        "Clé tombée de la passerelle, personne en dessous au moment de la chute.",
        "Passerelle dégagée.",
        ("Pas de plinthe sur la passerelle", "Plinthes posées, porte-outils fournis"),
    ),
)


def seed_incidents(org: Organisation) -> str:
    if SafetyIncident.objects.filter(organisation=org).exists():
        return "incidents : déjà présents"
    with transaction.atomic():
        return _seed(org)


def _seed(org: Organisation) -> str:
    users = {user.email: user for user in User.objects.filter(organisation=org)}
    declarer = users.get("technicien@demo.gmao") or users.get("responsable@demo.gmao")
    manager = users.get("hse@demo.gmao") or users.get("responsable@demo.gmao")
    site = Site.objects.filter(organisation=org, code="SFX").first()
    if declarer is None or manager is None or site is None:
        return "incidents : comptes ou site absents"
    orders = list(
        WorkOrder.objects.filter(
            site=site, wo_type__system_category="CORRECTIVE", asset__isnull=False
        ).order_by("code")[: len(CASES)]
    )
    people = list(
        Employee.objects.filter(
            site=site, status=EmployeeStatus.ACTIVE, job_title__code__in=("TECH", "CHEF")
        ).order_by("employee_number")[:3]
    )
    now = timezone.now()
    count = 0
    for index, (kind, severity, days, description, immediate, analysis) in enumerate(CASES):
        if index >= len(orders):
            break
        incident = incidents.declare(
            user=declarer,
            work_order=orders[index],
            incident_type=kind,
            severity=severity,
            occurred_at=now - timedelta(days=days),
            description=description,
            immediate_actions=immediate,
            involved=people[index : index + 1] or people[:1],
        )
        if analysis is not None:
            incidents.analyse(
                incident, user=manager, causes=analysis[0], corrective_actions=analysis[1]
            )
            if index == 2:
                incidents.close(incident, user=manager)
        count += 1
    return f"incidents : {count}"
