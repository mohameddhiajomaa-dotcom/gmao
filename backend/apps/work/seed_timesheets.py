"""Lot 24.2 (E79) : feuilles de temps de démonstration, posées à la fin du jeu.

Techniciens et chefs d'équipe de Sfax, quatre dernières semaines : validées par le chef de
l'équipe (ou le responsable pour une personne sans équipe et pour le chef lui-même) ; la semaine
dernière, la feuille du technicien de démonstration est soumise (à valider par le chef d'équipe) ;
il y a deux semaines, une feuille est refusée. Une réunion hors OT le lundi. Aucun pointage n'est
créé après ce jeu (les semaines soumises ou validées sont verrouillées). Rejouable."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Organisation, Site, User
from apps.core.services.notifications import suppressed
from apps.people.models import Employee, EmployeeStatus, Team
from apps.work.models import TimeEntry, Timesheet
from apps.work.services import timesheets

WEEKS = 4


def seed_timesheets(org: Organisation) -> str:
    if Timesheet.objects.filter(employee__organisation=org).exists():
        return "feuilles de temps : déjà présentes"
    with transaction.atomic(), suppressed():
        return _seed(org)


def _validator(person: Employee, manager):
    if person.team_id is None:
        return manager
    leader = Team.objects.filter(pk=person.team_id).values_list("leader__user", flat=True).first()
    if leader is None or leader == person.user_id:
        return manager
    return User.objects.get(pk=leader)


def _seed(org: Organisation) -> str:
    users = {user.email: user for user in User.objects.filter(organisation=org)}
    manager = users.get("responsable@demo.gmao")
    demo = users.get("technicien@demo.gmao")
    site = Site.objects.filter(organisation=org, code="SFX").first()
    if manager is None or site is None:
        return "feuilles de temps : compte ou site absent"
    people = list(
        Employee.objects.filter(
            site=site,
            status=EmployeeStatus.ACTIVE,
            employer_company__isnull=True,
            job_title__code__in=("TECH", "CHEF"),
        )
        .select_related("site")
        .order_by("employee_number")
    )
    running = set(
        TimeEntry.objects.filter(ended_at__isnull=True).values_list("employee_id", flat=True)
    )
    candidates = [person for person in people if person.team_id and person.pk not in running]
    pending = next(
        (person for person in candidates if demo is not None and person.user_id == demo.pk),
        candidates[-1] if candidates else None,
    )
    today = timezone.localdate()
    this_week = today - timedelta(days=today.weekday())
    created = 0
    rejected_one = False
    for weeks_back in range(WEEKS, 0, -1):
        monday = this_week - timedelta(weeks=weeks_back)
        for index, person in enumerate(people):
            sheet = timesheets.sheet_for(person, monday, create=True)
            created += 1
            if index % 3 == 0:
                timesheets.save_line(
                    sheet,
                    day=monday,
                    kind="MEETING",
                    hours=Decimal("1.0"),
                    comment="Réunion sécurité du lundi",
                )
            try:
                timesheets.submit(sheet, today=monday + timedelta(days=6))
            except BusinessRuleError:
                continue  # chronomètre en cours : la feuille reste en brouillon
            validator = _validator(person, manager)
            if weeks_back == 1 and pending is not None and person.pk == pending.pk:
                continue  # à valider par le chef d'équipe
            if weeks_back == 2 and not rejected_one and person in candidates:
                timesheets.reject(
                    sheet,
                    actor=validator,
                    comment="Mardi : la réunion méthodes est à saisir hors OT.",
                )
                rejected_one = True
                continue
            timesheets.validate(sheet, actor=validator)
    return f"feuilles de temps : {created}"
