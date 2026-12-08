"""Échéances des plans préventifs (lot 16.1).

Calendrier : `FIXED` = échéances calées sur la date de départ (le 31 devient le dernier jour des
mois courts) ; `FLOATING` = intervalle compté depuis la dernière réalisation. Compteur : valeur
de réarmement + intervalle ; date estimée avec la moyenne journalière du compteur. Plusieurs
déclencheurs : le plus proche l'emporte."""

import math
from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone

from apps.preventive.models import ScheduleMode, TriggerType


def add_months(day: date, months: int, *, keep_day: int | None = None) -> date:
    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    wanted = keep_day or day.day
    return date(year, month, min(wanted, monthrange(year, month)[1]))


def shift(day: date, value: int, unit: str, *, keep_day: int | None = None) -> date:
    if unit == "DAY":
        return day + timedelta(days=value)
    if unit == "WEEK":
        return day + timedelta(weeks=value)
    if unit == "MONTH":
        return add_months(day, value, keep_day=keep_day)
    return add_months(day, 12 * value, keep_day=keep_day)


def _occurrence(trigger, index: int) -> date:
    anchor = trigger.anchor_date
    if trigger.interval_unit in ("MONTH", "YEAR"):
        return shift(
            anchor, index * trigger.interval_value, trigger.interval_unit, keep_day=anchor.day
        )
    return shift(anchor, index * trigger.interval_value, trigger.interval_unit)


def next_time_due(trigger, *, last_completed_on: date | None, last_due: date | None) -> date:
    if trigger.schedule_mode == ScheduleMode.FLOATING:
        if last_completed_on is None:
            return trigger.anchor_date
        return shift(last_completed_on, trigger.interval_value, trigger.interval_unit)
    floor = last_due
    index = 0
    current = _occurrence(trigger, index)
    while floor is not None and current <= floor:
        index += 1
        current = _occurrence(trigger, index)
    return current


def meter_due(trigger) -> tuple[Decimal, date | None]:
    """(valeur du compteur à atteindre, date estimée ou None sans moyenne)."""
    meter = trigger.meter
    current = Decimal(meter.current_value or 0)
    base = Decimal(trigger.last_meter_value or 0)
    if current < base:  # compteur remis à zéro : on repart de zéro
        base = Decimal(0)
    target = base + Decimal(trigger.meter_interval)
    today = timezone.localdate()
    if current >= target:
        return target, today
    average = Decimal(meter.avg_daily_usage or 0)
    if average <= 0:
        return target, None
    days = math.ceil((target - current) / average)
    return target, today + timedelta(days=days)


def last_due(plan) -> date | None:
    """Dernière échéance traitée : OT du plan, ou préventive réalisée pendant un correctif
    (fenêtre d'opportunité, bloc 3.2)."""
    row = plan.work_orders.exclude(pm_due_date__isnull=True).order_by("-pm_due_date").first()
    taken = plan.opportunities.order_by("-due_date").values_list("due_date", flat=True).first()
    dates = [day for day in (row.pm_due_date if row else None, taken) if day is not None]
    return max(dates) if dates else None


def trigger_due(trigger, plan, *, previous: date | None = None) -> date | None:
    if trigger.trigger_type == TriggerType.CONDITION:
        return None  # déclenché par une alerte, sans échéance prévisible (lot 27.2)
    if trigger.trigger_type == TriggerType.TIME:
        return next_time_due(
            trigger,
            last_completed_on=plan.last_completed_on,
            last_due=previous if previous is not None else last_due(plan),
        )
    return meter_due(trigger)[1]


def next_due(plan) -> date | None:
    previous = last_due(plan)
    dates = [
        due
        for due in (trigger_due(t, plan, previous=previous) for t in plan.triggers.all())
        if due is not None
    ]
    return min(dates) if dates else None
