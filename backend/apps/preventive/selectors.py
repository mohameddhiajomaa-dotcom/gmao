"""Onglet « Gamme de maintenance » de la fiche machine (bloc 3.2, E58)."""

from apps.preventive.models import PMPlan, PMPlanStatus, TriggerType
from apps.preventive.services.plans import periodicity_days

UNITS = {
    "DAY": ("jour", "jours"),
    "WEEK": ("semaine", "semaines"),
    "MONTH": ("mois", "mois"),
    "YEAR": ("an", "ans"),
}


def periodicity(plan: PMPlan) -> str:
    """Libellé lisible des déclencheurs : « Tous les 1 mois », « Tous les 500 h »."""
    parts = []
    for trigger in plan.triggers.all():
        if trigger.trigger_type == TriggerType.TIME:
            one, many = UNITS.get(trigger.interval_unit, ("", ""))
            unit = one if trigger.interval_value == 1 and one != "mois" else many
            parts.append(f"Tous les {trigger.interval_value} {unit}")
        elif trigger.meter_id:
            value = f"{trigger.meter_interval.normalize():f}"
            parts.append(f"Tous les {value} {trigger.meter.unit or trigger.meter.name}".strip())
    return " ou ".join(parts)


def _meter_unit(plan: PMPlan) -> str | None:
    meters = [t.meter for t in plan.triggers.all() if t.trigger_type == TriggerType.METER]
    return (meters[0].unit or meters[0].name) if meters else None


def machine_maintenance(machine) -> list[dict]:
    """Plans de la machine et de ses composants (hors routes), avec les actions de leur gamme."""
    plans = (
        PMPlan.objects.filter(
            asset__path__startswith=machine.path,
            status__in=[PMPlanStatus.ACTIVE, PMPlanStatus.SUSPENDED],
        )
        .select_related("asset", "job_plan")
        .prefetch_related(
            "triggers__meter",
            "job_plan__tasks__trade",
            "job_plan__tasks__tool",
            "job_plan__parts__item__stock_unit",
        )
        .order_by("code")
    )
    return [
        {
            "id": plan.pk,
            "code": plan.code,
            "name": plan.name,
            "target_code": plan.asset.code,
            "job_plan_code": plan.job_plan.code,
            "job_plan_name": plan.job_plan.name,
            "periodicity": periodicity(plan),
            "periodicity_days": periodicity_days(plan),
            "next_due_date": plan.next_due_date,
            "last_completed_on": plan.last_completed_on,
            "opportunity_days": plan.opportunity_days,
            "opportunity_meter": plan.opportunity_meter,
            "meter_unit": _meter_unit(plan),
            "priority": plan.priority,
            "status": plan.status,
            "tasks": [
                {
                    "sequence": task.sequence,
                    "description": task.description,
                    "trade_name": task.trade.name if task.trade_id else None,
                    "tool_label": task.tool.label_fr if task.tool_id else None,
                    "duration_hours": task.duration_hours,
                    "headcount": task.headcount,
                    "priority": task.priority,
                }
                for task in plan.job_plan.tasks.all()
            ],
            "parts": [
                {
                    "item_code": part.item.code,
                    "item_name": part.item.name,
                    "quantity": part.quantity,
                    "unit": part.item.stock_unit.code if part.item.stock_unit_id else "",
                }
                for part in sorted(plan.job_plan.parts.all(), key=lambda row: row.item.code)
            ],
        }
        for plan in plans
    ]
