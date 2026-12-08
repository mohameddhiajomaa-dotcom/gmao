"""Plans préventifs (lot 16.1) : gamme active appliquée à une machine ou un emplacement, avec
un ou plusieurs déclencheurs (calendrier, compteur de la cible ou de son arbre)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.preventive.models import (
    IntervalUnit,
    JobPlanStatus,
    PMPlan,
    PMPlanStatus,
    PMTrigger,
    ScheduleMode,
    TriggerType,
)
from apps.preventive.services import schedule


def _stamp(row, actor) -> None:
    if actor is not None:
        row.updated_by = actor
        if row._state.adding:
            row.created_by = actor


def _check_triggers(plan: PMPlan, triggers: list[dict]) -> list[str]:
    problems = []
    if not triggers:
        return [_("Ajoutez au moins un déclencheur.")]
    for row in triggers:
        kind = row.get("trigger_type")
        if kind == TriggerType.TIME:
            if not row.get("interval_value") or row.get("interval_unit") not in IntervalUnit.values:
                problems.append(_("Un déclencheur calendaire a un intervalle et une unité."))
            if row.get("anchor_date") is None:
                problems.append(_("Un déclencheur calendaire a une date de départ."))
            if row.get("schedule_mode", ScheduleMode.FIXED) not in ScheduleMode.values:
                problems.append(_("Mode inconnu."))
        elif kind == TriggerType.CONDITION:
            point = row.get("measurement_point")
            if point is None or row.get("condition_level") not in ("WARNING", "ALARM"):
                problems.append(_("Un déclencheur conditionnel a un point de mesure et un niveau."))
            elif plan.asset_id is None or not point.asset.path.startswith(plan.asset.path):
                problems.append(_("Le point de mesure doit appartenir à la machine du plan."))
        elif kind == TriggerType.METER:
            meter = row.get("meter")
            if meter is None or not row.get("meter_interval") or row["meter_interval"] <= 0:
                problems.append(_("Un déclencheur compteur a un compteur et un intervalle."))
            elif plan.asset_id is None or not meter.asset.path.startswith(plan.asset.path):
                problems.append(_("Le compteur doit appartenir à la machine du plan."))
        else:
            problems.append(_("Type de déclencheur inconnu."))
    return problems


@transaction.atomic
def save_plan(plan: PMPlan, *, triggers: list[dict], actor=None) -> PMPlan:
    errors: dict[str, list[str]] = {}
    plan.code = (plan.code or "").strip().upper()
    plan.name = (plan.name or "").strip()
    if not plan.code:
        errors["code"] = [_("Ce champ est obligatoire.")]
    if not plan.name:
        errors["name"] = [_("Ce champ est obligatoire.")]
    duplicate = PMPlan.objects.filter(site_id=plan.site_id, code__iexact=plan.code)
    if not plan._state.adding:
        duplicate = duplicate.exclude(pk=plan.pk)
    if plan.code and duplicate.exists():
        errors["code"] = [_("Ce code existe déjà sur ce site.")]
    targets = [t for t in (plan.asset, plan.location, plan.route) if t is not None]
    if len(targets) != 1:
        errors["asset"] = [_("Choisissez une machine, un emplacement ou une route.")]
    elif targets[0].site_id != plan.site_id:
        errors["asset"] = [_("La cible doit être sur le site du plan.")]
    elif plan.route_id and not plan.route.stops.exists():
        errors["route"] = [_("La route n'a aucun arrêt.")]
    job_plan = plan.job_plan
    if (
        job_plan.status != JobPlanStatus.ACTIVE
        or job_plan.organisation_id != plan.site.organisation_id
    ):
        errors["job_plan"] = [_("Choisissez une gamme active.")]
    if plan.wo_type.domain != "wo_type":
        errors["wo_type"] = [_("Type d'OT inconnu.")]
    problems = _check_triggers(plan, triggers)
    if problems:
        errors["triggers"] = problems
    conditional = any(row.get("trigger_type") == TriggerType.CONDITION for row in triggers)
    if conditional and plan.wo_type.system_category != "PREVENTIVE_CONDITION":
        errors["wo_type"] = [_("Un plan conditionnel crée des OT « Préventif conditionnel ».")]
    if errors:
        raise ValidationError(errors)
    _stamp(plan, actor)
    plan.save()
    plan.triggers.all().delete()
    for row in triggers:
        meter = row.get("meter")
        PMTrigger.objects.create(
            pm_plan=plan,
            trigger_type=row["trigger_type"],
            interval_value=row.get("interval_value"),
            interval_unit=row.get("interval_unit") or "",
            schedule_mode=row.get("schedule_mode") or ScheduleMode.FIXED,
            anchor_date=row.get("anchor_date"),
            meter=meter,
            meter_interval=row.get("meter_interval"),
            measurement_point=row.get("measurement_point"),
            condition_level=row.get("condition_level") or "",
            last_meter_value=(
                row.get("last_meter_value")
                if row.get("last_meter_value") is not None
                else (meter.current_value or 0 if meter is not None else None)
            ),
        )
    refresh(plan)
    return plan


def refresh(plan: PMPlan) -> PMPlan:
    plan.next_due_date = schedule.next_due(plan)
    PMPlan.objects.filter(pk=plan.pk).update(next_due_date=plan.next_due_date)
    return plan


@transaction.atomic
def set_status(plan: PMPlan, status: str, *, actor=None) -> PMPlan:
    if status not in PMPlanStatus.values:
        raise ValidationError({"status": [_("Statut inconnu.")]})
    plan.status = status
    _stamp(plan, actor)
    plan.save(update_fields=["status", "updated_by", "updated_at"])
    return plan


UNIT_DAYS = {"DAY": 1, "WEEK": 7, "MONTH": 30, "YEAR": 365}


def periodicity_days(plan: PMPlan) -> int | None:
    """Plus courte périodicité calendaire du plan, en jours (mois = 30, an = 365)."""
    values = [
        trigger.interval_value * UNIT_DAYS[trigger.interval_unit]
        for trigger in plan.triggers.filter(trigger_type=TriggerType.TIME)
        if trigger.interval_value and trigger.interval_unit in UNIT_DAYS
    ]
    return min(values) if values else None


@transaction.atomic
def set_opportunity(plan: PMPlan, *, days, meter, actor=None) -> PMPlan:
    """Bloc 3.2 (E58) : marge avant l'échéance saisie par l'utilisateur ; vide = pas de
    fenêtre. Elle reste inférieure à la périodicité (sinon on ferait le préventif trop tôt)."""
    errors: dict[str, list[str]] = {}
    if days is not None:
        period = periodicity_days(plan)
        if period is None:
            errors["opportunity_days"] = [_("Le plan n'a pas de déclencheur calendaire.")]
        elif days >= period:
            errors["opportunity_days"] = [
                _("La marge doit rester inférieure à la périodicité (%(days)s jours).")
                % {"days": period}
            ]
    if meter is not None:
        intervals = [
            trigger.meter_interval
            for trigger in plan.triggers.filter(trigger_type=TriggerType.METER)
            if trigger.meter_interval
        ]
        if not intervals:
            errors["opportunity_meter"] = [_("Le plan n'a pas de déclencheur compteur.")]
        elif meter <= 0 or meter >= min(intervals):
            errors["opportunity_meter"] = [
                _("La marge doit rester inférieure à l'intervalle du compteur.")
            ]
    if errors:
        raise ValidationError(errors)
    plan.opportunity_days = days
    plan.opportunity_meter = meter
    _stamp(plan, actor)
    plan.save(update_fields=["opportunity_days", "opportunity_meter", "updated_by", "updated_at"])
    return plan
