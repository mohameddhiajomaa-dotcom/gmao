"""Bloc 3.2 (E58) : jeu de démonstration de la gamme de maintenance et de la fenêtre
d'opportunité. Marges des plans (2 j mensuel, 4 j trimestriel, 7 j semestriel, 10 j annuel,
5 % de l'intervalle d'un compteur), outillage et priorité des actions des gammes, et au moins un
OT correctif ouvert avec une préventive à réaliser pendant l'arrêt. Idempotent (drapeau)."""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.core.models import LookupValue, Organisation
from apps.preventive.models import JobPlanTask, PMPlan, TriggerType
from apps.preventive.services import opportunity, plans
from apps.work.models import WorkOrder
from apps.work.selectors import machine_of

FLAG = "demo_opportunity"
MARGINS = {("MONTH", 1): 2, ("MONTH", 3): 4, ("MONTH", 6): 7, ("YEAR", 1): 10}
# Mots de l'action → outil (liste « Outillage »).
TOOLS = (
    (("thermographie", "caméra"), "CAMERA_TH"),
    (("serrage", "resserrer", "couple"), "CLE_DYN"),
    (("sécurité", "électrique", "armoire", "mesurer"), "MULTIMETRE"),
)


def _summary(org) -> str:
    with_margin = PMPlan.objects.filter(site__organisation=org).exclude(
        opportunity_days__isnull=True, opportunity_meter__isnull=True
    )
    open_breakdowns = WorkOrder.objects.filter(
        organisation=org, wo_type__system_category="CORRECTIVE", asset__isnull=False
    ).exclude(base_state__in=("CLOSED", "CANCELLED"))
    proposed = sum(1 for order in open_breakdowns if opportunity.candidates(order))
    return (
        f"gamme de maintenance : {with_margin.count()} plans avec une marge, "
        f"{proposed} OT correctifs avec une préventive à réaliser"
    )


def _margins(org) -> None:
    for plan in PMPlan.objects.filter(site__organisation=org).prefetch_related("triggers"):
        days = meter = None
        for trigger in plan.triggers.all():
            if trigger.trigger_type == TriggerType.TIME:
                days = MARGINS.get((trigger.interval_unit, trigger.interval_value), days)
            elif trigger.meter_interval:
                meter = (trigger.meter_interval * Decimal("0.05")).quantize(Decimal("0.1"))
        if days is not None or meter is not None:
            plans.set_opportunity(plan, days=days, meter=meter)


def _tools(org) -> None:
    tools = {row.code: row for row in LookupValue.objects.filter(organisation=org, domain="tool")}
    for task in JobPlanTask.objects.filter(job_plan__organisation=org, tool__isnull=True):
        text = task.description.lower()
        code = next((value for words, value in TOOLS if any(w in text for w in words)), None)
        priority = 1 if "sécurité" in text else 2 if task.result_type == "MEASURE" else 3
        JobPlanTask.objects.filter(pk=task.pk).update(tool=tools.get(code), priority=priority)


def _one_breakdown_in_window(org) -> None:
    """Si aucun correctif ouvert ne tombe dans une marge, rapproche l'échéance d'un plan
    mensuel de sa machine (dans 2 jours), sans OT préventif déjà généré pour cette échéance."""
    today = timezone.localdate()
    open_breakdowns = WorkOrder.objects.filter(
        organisation=org, wo_type__system_category="CORRECTIVE", asset__isnull=False
    ).exclude(base_state__in=("CLOSED", "CANCELLED"))
    if any(opportunity.candidates(order) for order in open_breakdowns):
        return
    for order in open_breakdowns.select_related("asset").order_by("code"):
        machine = machine_of(order.asset)
        plan = (
            PMPlan.objects.filter(
                asset__path__startswith=machine.path, opportunity_days__isnull=False
            )
            .exclude(work_orders__pm_due_date__gte=today)
            .first()
        )
        if plan is None:
            continue
        trigger = plan.triggers.filter(trigger_type=TriggerType.TIME).first()
        trigger.anchor_date = today + timedelta(days=2)
        trigger.save(update_fields=["anchor_date", "updated_at"])
        plans.refresh(plan)
        return


@transaction.atomic
def seed_opportunity(org: Organisation) -> str:
    if (org.settings or {}).get(FLAG):
        return _summary(org)
    _margins(org)
    _tools(org)
    _one_breakdown_in_window(org)
    org.settings = {**(org.settings or {}), FLAG: True}
    org.save(update_fields=["settings"])
    return _summary(org)
