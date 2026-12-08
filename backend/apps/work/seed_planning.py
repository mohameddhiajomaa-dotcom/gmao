"""Planning de démonstration (lot 17.2) : environ la moitié du backlog de chaque site est placée
sur les postes de cette semaine et de la suivante, à la suite, sans chevauchement ; le reste
reste au backlog. L'affectation « à réaffecter » vient du jeu des calendriers (lot 13.1).
Une personne refusée par la règle 13 est sautée. Idempotent ; aucun e-mail."""

from datetime import timedelta
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.models import Organisation, Site, User
from apps.core.services.notifications import suppressed
from apps.people.services import availability
from apps.work.models import WorkOrder, WorkOrderAssignment
from apps.work.services import planning

FLAG = "demo_planning"
PLANNER = "methodes@demo.gmao"


def _summary(org) -> str:
    today = timezone.localdate()
    monday = today - timedelta(days=today.weekday())
    planned = WorkOrderAssignment.objects.filter(
        work_order__organisation=org,
        scheduled_start__date__gte=monday,
        scheduled_start__date__lt=monday + timedelta(days=14),
    ).count()
    planner = User.objects.filter(organisation=org, email=PLANNER).first()
    waiting = reassign = 0
    if planner is not None:
        for site in Site.objects.filter(organisation=org):
            try:
                waiting += len(planning.backlog(planner, site_id=site.pk))
                reassign += len(planning.to_reassign(planner, site_id=site.pk))
            except PermissionDenied:
                continue
    return (
        f"planning : {planned} créneaux sur cette semaine et la suivante, "
        f"{waiting} OT au backlog, {reassign} à réaffecter"
    )


def _workdays(today):
    monday = today - timedelta(days=today.weekday())
    return [
        day
        for day in (monday + timedelta(days=offset) for offset in range(12))
        if day.weekday() < 5 and day >= today
    ]


@transaction.atomic
def seed_planning(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return _summary(org)
    planner = User.objects.filter(organisation=org, email=PLANNER).first()
    if planner is None:
        return _summary(org)
    days = _workdays(timezone.localdate())
    with suppressed():
        for site in Site.objects.filter(organisation=org).order_by("code"):
            try:
                rows = planning.backlog(planner, site_id=site.pk)
                people = planning.resources(planner, site.pk)
            except PermissionDenied:
                continue
            cursors: dict = {}
            turn = 0
            wanted, done = len(rows) // 2, 0
            # Tout le backlog est parcouru jusqu'à en planifier la moitié : un OT dont personne
            # ne remplit les exigences (règle 13) est passé, sans dépendre de l'ordre du jour.
            for row in rows:
                if done >= wanted:
                    break
                order = WorkOrder.objects.get(pk=row["id"])
                hours = max(Decimal(1), Decimal(row["hours_to_plan"] or 0))
                placed = False
                for day in days:
                    for shift in range(len(people)):
                        person = people[(turn + shift) % len(people)]
                        slots = availability.shifts(person, day, day)
                        if not slots:
                            continue
                        slot = slots[0]
                        start = cursors.get((person.pk, day), slot.starts_at + timedelta(hours=1))
                        end = start + timedelta(hours=float(hours))
                        if end > slot.ends_at:
                            continue
                        try:
                            planning.schedule(
                                order, user=planner, employee=person, start=start, end=end
                            )
                        except (
                            ValidationError,
                            BusinessRuleError,
                            PermissionDenied,
                            # Bloc 6.2 : le jeu ne sort pas un préventif de sa semaine
                            # d'échéance ni un OT de son équipe ; il essaie la suivante.
                            planning.ConfirmationRequiredError,
                        ):
                            continue
                        cursors[(person.pk, day)] = end + timedelta(minutes=30)
                        placed = True
                        break
                    if placed:
                        break
                done += int(placed)
                turn += 1
    org.settings = {**(org.settings or {}), FLAG: True}
    org.save(update_fields=["settings"])
    return _summary(org)
