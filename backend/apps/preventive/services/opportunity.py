"""Fenêtre d'opportunité (bloc 3.2, E58) : une panne survient alors qu'une préventive de la
machine (ou d'un composant) arrive à échéance dans la marge saisie sur son plan, ou est en
retard. L'OT correctif propose de la réaliser pendant l'arrêt ; acceptée, l'échéance compte
comme traitée (pas de second OT). À la clôture du correctif : « ancrage gardé » (la suite du
calendrier ne bouge pas) ou « recalé » (la suite part de la réalisation)."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.preventive.models import (
    PMOpportunity,
    PMPlan,
    PMPlanStatus,
    ScheduleMode,
    TriggerType,
)
from apps.preventive.services import generation, plans, schedule

FINISHED = ("CLOSED", "CANCELLED")
STARTED = ("IN_PROGRESS", "COMPLETED", "CLOSED")


@dataclass(frozen=True)
class Opportunity:
    plan: PMPlan
    due_date: date
    days_left: int
    overdue: bool
    meter_left: Decimal | None
    next_if_kept: date | None
    next_if_reset: date | None

    @property
    def code(self) -> str:
        return self.plan.code


def _eligible(work_order) -> bool:
    return (
        work_order.asset_id is not None
        and work_order.base_state not in FINISHED
        and work_order.wo_type.system_category == "CORRECTIVE"
    )


def _calendar_trigger(plan: PMPlan):
    rows = [t for t in plan.triggers.all() if t.trigger_type == TriggerType.TIME]
    return (
        min(rows, key=lambda t: plans.UNIT_DAYS[t.interval_unit] * t.interval_value)
        if rows
        else None
    )


def _meter_left(plan: PMPlan) -> Decimal | None:
    lefts = [
        schedule.meter_due(trigger)[0] - Decimal(trigger.meter.current_value or 0)
        for trigger in plan.triggers.all()
        if trigger.trigger_type == TriggerType.METER
    ]
    return min(lefts) if lefts else None


def _taken(plan: PMPlan, due: date) -> bool:
    if PMOpportunity.objects.filter(pm_plan=plan, due_date=due).exists():
        return True
    return plan.work_orders.filter(pm_due_date=due, base_state__in=STARTED).exists()


def candidates(work_order, today: date | None = None) -> list[Opportunity]:
    from apps.work.selectors import machine_of

    if not _eligible(work_order):
        return []
    today = today or timezone.localdate()
    machine = machine_of(work_order.asset)
    rows = (
        PMPlan.objects.filter(
            asset__path__startswith=machine.path,
            status=PMPlanStatus.ACTIVE,
            next_due_date__isnull=False,
        )
        .select_related("asset")
        .prefetch_related("triggers__meter")
        .order_by("next_due_date", "code")
    )
    found = []
    for plan in rows:
        # Échéance déjà générée mais pas commencée (anticipation du plan) : c'est elle qu'on
        # peut réaliser pendant l'arrêt, avant la prochaine échéance calculée.
        pending = (
            plan.work_orders.filter(pm_due_date__isnull=False)
            .exclude(base_state__in=(*STARTED, "CANCELLED"))
            .order_by("pm_due_date")
            .values_list("pm_due_date", flat=True)
            .first()
        )
        due = min(day for day in (pending, plan.next_due_date) if day is not None)
        meter_left = _meter_left(plan)
        in_window = due < today or (
            plan.opportunity_days is not None and (due - today).days <= plan.opportunity_days
        )
        if not in_window and plan.opportunity_meter is not None and meter_left is not None:
            in_window = meter_left <= plan.opportunity_meter
        if not in_window or _taken(plan, due):
            continue
        trigger = _calendar_trigger(plan)
        found.append(
            Opportunity(
                plan=plan,
                due_date=due,
                days_left=(due - today).days,
                overdue=due < today,
                meter_left=meter_left,
                next_if_kept=None
                if trigger is None
                else schedule.shift(
                    due,
                    trigger.interval_value,
                    trigger.interval_unit,
                    keep_day=trigger.anchor_date.day
                    if trigger.schedule_mode == ScheduleMode.FIXED
                    else None,
                ),
                next_if_reset=None
                if trigger is None
                else schedule.shift(today, trigger.interval_value, trigger.interval_unit),
            )
        )
    return found


def can_accept(user, work_order) -> bool:
    from apps.work.permissions import can_change, can_execute

    return _eligible(work_order) and (can_change(user, work_order) or can_execute(user, work_order))


@transaction.atomic
def accept(work_order, plan: PMPlan, *, keep_anchor: bool, user) -> PMOpportunity:
    """Ajoute la préventive à l'OT correctif : tâches à la suite, kit, compétences, outillage."""
    from apps.work.models import WorkOrderPart, WorkOrderRequiredSkill
    from apps.work.services import parts_stock

    if user is not None and not can_accept(user, work_order):
        raise PermissionDenied(_("Vous ne pouvez pas modifier cet OT."))
    match = next((row for row in candidates(work_order) if row.plan.pk == plan.pk), None)
    if match is None:
        raise ValidationError({"pm_plan": [_("Ce plan n'est pas à réaliser pendant cet OT.")]})
    last = work_order.tasks.order_by("-sequence").values_list("sequence", flat=True).first() or 0
    generation.copy_tasks(work_order, plan, start=last)
    job_plan = plan.job_plan
    for line in job_plan.parts.select_related("item"):
        part = WorkOrderPart.objects.create(
            work_order=work_order,
            item=line.item,
            description=line.item.name,
            quantity_planned=line.quantity,
            created_by=user,
            updated_by=user,
        )
        parts_stock.reserve_part(part, user=user)
    for skill in job_plan.skills.all():
        WorkOrderRequiredSkill.objects.get_or_create(
            work_order=work_order, skill=skill.skill, defaults={"min_level": skill.min_level}
        )
    generation.copy_tools(work_order, job_plan, user=user)
    row = PMOpportunity.objects.create(
        work_order=work_order,
        pm_plan=plan,
        due_date=match.due_date,
        keep_anchor=keep_anchor,
        created_by=user,
        updated_by=user,
    )
    plans.refresh(plan)  # l'échéance est traitée : la suivante devient la prochaine
    return row


def _cancel(order, *, comment: str, user) -> None:
    """Annule un OT préventif devenu inutile, sans passer par les droits du workflow, mais avec
    l'historique et les crochets d'annulation (réservations libérées…)."""
    from apps.work.models import BaseState, WorkOrderStatus, WorkOrderStatusHistory
    from apps.work.services.workflow import hooks_for

    target = (
        WorkOrderStatus.objects.filter(
            organisation_id=order.organisation_id, base_state=BaseState.CANCELLED
        )
        .order_by("rank")
        .first()
    )
    from_status, from_state = order.status, order.base_state
    order.status, order.base_state = target, BaseState.CANCELLED
    order.save(update_fields=["status", "base_state", "updated_at"])
    WorkOrderStatusHistory.objects.create(
        work_order=order,
        from_status=from_status,
        to_status=target,
        changed_by=user,
        comment=comment,
    )
    for hook in hooks_for(BaseState.CANCELLED):
        hook(order, user, from_state)


def on_closed(work_order, user, from_state) -> None:
    """Crochet de clôture : applique les préventives réalisées pendant l'OT correctif."""
    today = timezone.localdate()
    for row in work_order.pm_opportunities.filter(applied_at__isnull=True).select_related(
        "pm_plan"
    ):
        plan = row.pm_plan
        plan.last_completed_on = row.due_date if row.keep_anchor else today
        plan.save(update_fields=["last_completed_on", "updated_at"])
        for trigger in plan.triggers.select_related("meter"):
            if trigger.trigger_type == TriggerType.METER:
                target, _estimated = schedule.meter_due(trigger)
                trigger.last_meter_value = (
                    target if row.keep_anchor else (trigger.meter.current_value or 0)
                )
                trigger.save(update_fields=["last_meter_value", "updated_at"])
            elif not row.keep_anchor and trigger.schedule_mode == ScheduleMode.FIXED:
                trigger.anchor_date = today
                trigger.save(update_fields=["anchor_date", "updated_at"])
        comment = _("Réalisé pendant %(code)s.") % {"code": work_order.code}
        for order in plan.work_orders.filter(pm_due_date=row.due_date).exclude(
            base_state__in=(*STARTED, "CANCELLED")
        ):
            _cancel(order, comment=comment, user=user)
        row.applied_at = timezone.now()
        row.save(update_fields=["applied_at", "updated_at"])
        plans.refresh(plan)


def on_cancelled(work_order, user, from_state) -> None:
    """Crochet d'annulation : l'échéance redevient à faire."""
    rows = work_order.pm_opportunities.filter(applied_at__isnull=True)
    touched = [row.pm_plan for row in rows.select_related("pm_plan")]
    rows.delete()
    for plan in touched:
        plans.refresh(plan)
