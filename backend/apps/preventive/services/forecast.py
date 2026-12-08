"""Prévisionnel 12 mois et échéancier d'un plan (lot 16.2).

Échéances connues = OT du plan (`pm_due_date`) : réalisé (terminé ou clôturé), sauté (annulé),
en retard (ouvert et échu) ou prévu (ouvert, à venir). Au-delà du dernier OT, les échéances sont
projetées : chaque déclencheur propose sa suivante en supposant la réalisation à la date de
l'échéance (date fixe : occurrence suivante ; glissante : + intervalle ; compteur : + intervalle
÷ moyenne journalière) et la plus proche l'emporte. Un plan suspendu ou une gamme non active ne
projette rien. Taux de réalisation = réalisées ÷ (réalisées + en retard + sautées)."""

import math
from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.preventive.models import JobPlanStatus, PMPlanStatus, ScheduleMode, TriggerType
from apps.preventive.services import schedule

DONE_STATES = ("COMPLETED", "CLOSED")
MAX_STEPS = 2000


def _step(trigger, current: date) -> date | None:
    if trigger.trigger_type == TriggerType.CONDITION:
        return None
    if trigger.trigger_type == TriggerType.TIME:
        if trigger.schedule_mode == ScheduleMode.FLOATING:
            return schedule.shift(current, trigger.interval_value, trigger.interval_unit)
        return schedule.next_time_due(trigger, last_completed_on=None, last_due=current)
    average = Decimal(trigger.meter.avg_daily_usage or 0)
    if average <= 0:
        return None
    return current + timedelta(days=max(1, math.ceil(Decimal(trigger.meter_interval) / average)))


def prefetch(plans):
    """Plans prêts pour le prévisionnel : OT datés chargés en une fois (défaut 132) ; les
    déclencheurs et leurs compteurs viennent du queryset de la vue (`triggers__meter`)."""
    from django.db.models import Prefetch

    from apps.work.models import WorkOrder

    return plans.select_related("site", "job_plan", "asset", "location", "route").prefetch_related(
        Prefetch(
            "work_orders",
            queryset=WorkOrder.objects.filter(pm_due_date__isnull=False).order_by(
                "pm_due_date", "code"
            ),
            to_attr="dated_orders",
        ),
    )


def _dated_orders(plan) -> list:
    rows = getattr(plan, "dated_orders", None)
    if rows is None:
        rows = list(
            plan.work_orders.filter(pm_due_date__isnull=False).order_by("pm_due_date", "code")
        )
    return rows


def project(plan, *, after: date, until: date, limit: int | None = None) -> list[date]:
    """Échéances projetées strictement après `after`, jusqu'à `until` inclus."""
    if plan.status != PMPlanStatus.ACTIVE or plan.job_plan.status != JobPlanStatus.ACTIVE:
        return []
    triggers = list(plan.triggers.all())
    orders = _dated_orders(plan)
    # date.min = « aucun OT » sans nouvelle requête (même résultat que l'absence d'échéance).
    previous = orders[-1].pm_due_date if orders else date.min
    dates_due = [
        due
        for due in (schedule.trigger_due(t, plan, previous=previous) for t in triggers)
        if due is not None
    ]
    current = min(dates_due) if dates_due else None
    dates: list[date] = []
    for _index in range(MAX_STEPS):
        if current is None or current > until or (limit is not None and len(dates) >= limit):
            break
        if current > after:
            dates.append(current)
        following = [d for d in (_step(t, current) for t in triggers) if d and d > current]
        current = min(following) if following else None
    return dates


def _target_code(plan) -> str:
    target = plan.asset or plan.location or getattr(plan, "route", None)
    return target.code if target is not None else ""


def _known(order, today: date) -> dict:
    if order.base_state in DONE_STATES:
        status = "DONE"
    elif order.base_state == "CANCELLED":
        status = "SKIPPED"
    else:
        status = "LATE" if order.pm_due_date < today else "PLANNED"
    return {
        "date": order.pm_due_date,
        "status": status,
        "work_order": order.pk,
        "work_order_code": order.code,
        "done_on": timezone.localdate(order.actual_end) if order.actual_end else None,
    }


def forecast(plans, *, start: date, months: int = 12, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    end = schedule.add_months(start, months) - timedelta(days=1)
    labels = [schedule.add_months(start, index).strftime("%Y-%m") for index in range(months)]
    rows = []
    totals = {"due": 0, "done": 0, "late": 0, "skipped": 0}
    for plan in sorted(plans, key=lambda row: row.code):
        orders = _dated_orders(plan)
        occurrences = [_known(o, today) for o in orders if start <= o.pm_due_date <= end]
        last = orders[-1].pm_due_date if orders else date.min
        # Échéances projetées déjà passées : la génération n'en créera qu'une ; on n'en montre
        # qu'une, la plus ancienne (audit, défaut 131).
        missed = False
        for due in project(plan, after=last, until=end):
            if due < today:
                if missed:
                    continue
                missed = True
            if due >= start:
                occurrences.append(
                    {
                        "date": due,
                        "status": "LATE" if due < today else "FORECAST",
                        "work_order": None,
                        "work_order_code": "",
                        "done_on": None,
                    }
                )
        for row in occurrences:
            key = {"DONE": "done", "LATE": "late", "SKIPPED": "skipped"}.get(row["status"])
            if key:
                totals[key] += 1
                totals["due"] += 1
        rows.append(
            {
                "plan": plan.pk,
                "code": plan.code,
                "name": plan.name,
                "site_code": plan.site.code,
                "target_code": _target_code(plan),
                "job_plan_code": plan.job_plan.code,
                "status": plan.status,
                "occurrences": occurrences,
            }
        )
    rate = round(totals["done"] * 100 / totals["due"], 1) if totals["due"] else None
    return {"start": start, "months": labels, "rows": rows, "summary": {**totals, "rate": rate}}


def plan_schedule(plan, *, today: date | None = None) -> dict:
    today = today or timezone.localdate()
    orders = list(plan.work_orders.filter(pm_due_date__isnull=False).order_by("-pm_due_date"))
    last = orders[0].pm_due_date if orders else date.min
    upcoming = project(plan, after=last, until=date(today.year + 6, 12, 31), limit=5)
    return {
        "next": upcoming,
        "history": [
            {
                "id": order.pk,
                "code": order.code,
                "pm_due_date": order.pm_due_date,
                "base_state": order.base_state,
                "actual_end": order.actual_end,
            }
            for order in orders[:10]
        ],
    }
