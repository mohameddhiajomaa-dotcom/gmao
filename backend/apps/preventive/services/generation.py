"""Génération des OT préventifs (lot 16.1).

Un plan actif (gamme active) génère un OT quand une échéance calendaire moins l'anticipation est
atteinte, ou quand son compteur atteint l'intervalle (moins l'anticipation × la moyenne
journalière). L'OT copie la gamme (tâches, kit, compétences, consignation), naît « Approuvé » et
son kit est réservé. Anti-doublon : (plan, échéance). La clôture réarme le plan ; une échéance
annulée est sautée (le calendrier passe à la suivante)."""

from datetime import date, timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.preventive.models import JobPlanStatus, PMPlan, PMPlanStatus, TriggerType
from apps.preventive.services import plans as plan_services
from apps.preventive.services import schedule

FINISHED = ("CLOSED", "CANCELLED")


def _rearmed_since(plan: PMPlan) -> date:
    return plan.last_completed_on or date.min


def _due_today(plan: PMPlan, today: date) -> date | None:
    """Échéance à générer aujourd'hui, ou None."""
    lead = timedelta(days=plan.lead_time_days)
    previous = schedule.last_due(plan)
    candidates: list[date] = []
    for trigger in plan.triggers.select_related("meter"):
        if trigger.trigger_type == TriggerType.TIME:
            due = schedule.next_time_due(
                trigger, last_completed_on=plan.last_completed_on, last_due=previous
            )
            if due - lead <= today and (previous is None or due > previous):
                candidates.append(due)
            continue
        if trigger.trigger_type == TriggerType.CONDITION:
            continue  # généré par une alerte de mesure (`on_alert`), jamais la nuit
        already = (
            plan.work_orders.filter(pm_due_date__gt=_rearmed_since(plan)).exists()
            or plan.opportunities.filter(applied_at__isnull=True).exists()
        )
        if already and plan.last_completed_on is not None:
            continue
        if already and plan.last_completed_on is None:
            continue
        target, _estimated = schedule.meter_due(trigger)
        meter = trigger.meter
        average = Decimal(meter.avg_daily_usage or 0)
        if Decimal(meter.current_value or 0) >= target - average * plan.lead_time_days:
            candidates.append(today)
    return min(candidates) if candidates else None


def _has_open(plan: PMPlan) -> bool:
    return plan.work_orders.exclude(base_state__in=FINISHED).exists()


def copy_tasks(work_order, plan: PMPlan, *, start: int = 0) -> list:
    """Tâches de la gamme sur l'OT ; route : une série par arrêt (machine de l'arrêt).
    `start` : rang de départ (tâches ajoutées à la suite, bloc 3.2). Renvoie les arrêts
    ([None] hors route) pour multiplier le kit."""
    from apps.work.models import WorkOrderTask

    job_plan = plan.job_plan
    gamme_tasks = list(job_plan.tasks.all())
    # Route : une série de tâches par arrêt, dans l'ordre de la route (machine de l'arrêt).
    stops = (
        [
            stop
            for stop in plan.route.stops.select_related("asset")
            if stop.asset.status != "DECOMMISSIONED"  # audit, défaut 135
        ]
        if plan.route_id
        else [None]
    )
    sequence = start
    for stop in stops:
        for rank, task in enumerate(gamme_tasks):
            sequence += 1
            text = task.description
            if stop is not None:
                text = f"{stop.asset.code} · {text}"
                if rank == 0 and stop.instructions:
                    text = f"{text} — {stop.instructions}"
            WorkOrderTask.objects.create(
                work_order=work_order,
                sequence=sequence,
                description=text,
                asset=stop.asset if stop is not None else None,
                result_type=task.result_type,
                unit=task.unit,
                expected_min=task.expected_min,
                expected_max=task.expected_max,
            )
    return stops


def copy_tools(work_order, job_plan, *, user=None) -> None:
    """Bloc 3.2 (E58) : outillage des actions de la gamme, un par outil (déjà présents gardés)."""
    from apps.work.models import WorkOrderTool

    present = set(work_order.tools.values_list("tool_id", flat=True))
    for tool_id in dict.fromkeys(
        job_plan.tasks.exclude(tool__isnull=True).values_list("tool_id", flat=True)
    ):
        if tool_id not in present:
            WorkOrderTool.objects.create(
                work_order=work_order, tool_id=tool_id, created_by=user, updated_by=user
            )


@transaction.atomic
def create_order(plan: PMPlan, due: date, *, user=None):
    from apps.work.models import (
        BaseState,
        WorkOrderPart,
        WorkOrderRequiredSkill,
        WorkOrderStatus,
        WorkOrderStatusHistory,
    )
    from apps.work.services import orders, parts_stock

    job_plan = plan.job_plan
    description = "\n\n".join(
        part for part in (job_plan.description, job_plan.safety_instructions) if part
    )
    due_at = timezone.make_aware(
        timezone.datetime.combine(due, timezone.datetime.min.time()).replace(hour=16)
    )
    work_order = orders.create_work_order(
        user=user,
        title=plan.name,
        wo_type=plan.wo_type,
        asset=plan.asset,
        location=plan.route.location if plan.route_id else plan.location,
        priority=plan.priority,
        team=plan.team,
        description=description,
        due_date=due_at,
        estimated_hours=job_plan.estimated_hours,
        requires_loto=job_plan.requires_loto,
        pm_plan=plan,
        pm_due_date=due,
    )
    stops = copy_tasks(work_order, plan)
    for part in job_plan.parts.select_related("item"):
        WorkOrderPart.objects.create(
            work_order=work_order,
            item=part.item,
            description=part.item.name,
            quantity_planned=part.quantity * len(stops),
            created_by=user,
            updated_by=user,
        )
    for skill in job_plan.skills.all():
        WorkOrderRequiredSkill.objects.create(
            work_order=work_order, skill=skill.skill, min_level=skill.min_level
        )
    copy_tools(work_order, job_plan, user=user)
    approved = (
        WorkOrderStatus.objects.filter(
            organisation_id=work_order.organisation_id, base_state=BaseState.APPROVED
        )
        .order_by("rank")
        .first()
    )
    WorkOrderStatusHistory.objects.create(
        work_order=work_order,
        from_status=work_order.status,
        to_status=approved,
        changed_by=user,
        comment=_("Généré par le plan %(code)s (échéance du %(date)s).")
        % {"code": plan.code, "date": due.strftime("%d/%m/%Y")},
    )
    work_order.status = approved
    work_order.base_state = BaseState.APPROVED
    work_order.save(update_fields=["status", "base_state", "updated_at"])
    parts_stock.reserve(work_order, user=user)
    return work_order


def generate_due(today: date | None = None, *, plans=None) -> list:
    today = today or timezone.localdate()
    rows = PMPlan.objects.filter(
        status=PMPlanStatus.ACTIVE, job_plan__status=JobPlanStatus.ACTIVE
    ).select_related("job_plan", "asset", "location", "route", "site", "wo_type", "team")
    if plans is not None:
        rows = rows.filter(pk__in=[plan.pk for plan in plans])
    created = []
    for plan in rows:
        if plan.skip_if_open and _has_open(plan):
            continue
        due = _due_today(plan, today)
        if due is None or plan.work_orders.filter(pm_due_date=due).exists():
            continue
        if plan.opportunities.filter(due_date=due).exists():  # réalisée pendant un correctif
            continue
        try:
            with transaction.atomic():
                created.append(create_order(plan, due))
        except IntegrityError:  # généré en même temps ailleurs (anti-doublon)
            continue
        plan_services.refresh(plan)
    return created


def generate_now(plan: PMPlan, *, user):
    """« Générer maintenant » : OT à la date du jour, même hors échéance."""
    today = timezone.localdate()
    due = today
    while plan.work_orders.filter(pm_due_date=due).exists():
        due += timedelta(days=1)
    work_order = create_order(plan, due, user=user)
    plan_services.refresh(plan)
    return work_order


def on_closed(work_order, user, from_state) -> None:
    """Réarmement à la clôture d'un OT du plan (crochet du workflow)."""
    plan = getattr(work_order, "pm_plan", None)
    if plan is None:
        return
    plan.last_completed_on = timezone.localdate()
    plan.save(update_fields=["last_completed_on", "updated_at"])
    for trigger in plan.triggers.filter(trigger_type=TriggerType.METER).select_related("meter"):
        trigger.last_meter_value = trigger.meter.current_value or 0
        trigger.save(update_fields=["last_meter_value", "updated_at"])
    plan_services.refresh(plan)


def on_reading(meter, reading) -> None:
    """Relevé de compteur : les plans qui en dépendent génèrent s'ils sont échus."""
    plans_on_meter = PMPlan.objects.filter(
        Q(triggers__meter=meter), status=PMPlanStatus.ACTIVE
    ).distinct()
    if plans_on_meter.exists():
        generate_due(plans=list(plans_on_meter))


def on_alert(alert, level: str) -> list:
    """Alerte de mesure (lot 27.2, E82) : les plans conditionnels de ce point dont le niveau est
    atteint génèrent un OT à la date du jour, sauf s'ils en ont déjà un ouvert."""
    levels = ("WARNING", "ALARM") if level == "ALARM" else ("WARNING",)
    rows = (
        PMPlan.objects.filter(
            status=PMPlanStatus.ACTIVE,
            job_plan__status=JobPlanStatus.ACTIVE,
            triggers__trigger_type=TriggerType.CONDITION,
            triggers__measurement_point=alert.point_id,
            triggers__condition_level__in=levels,
        )
        .select_related("job_plan", "asset", "location", "route", "site", "wo_type", "team")
        .distinct()
    )
    created = []
    today = timezone.localdate()
    for plan in rows:
        if _has_open(plan) or plan.work_orders.filter(pm_due_date=today).exists():
            continue
        try:
            with transaction.atomic():
                created.append(create_order(plan, today))
        except IntegrityError:
            continue
        plan_services.refresh(plan)
    return created
