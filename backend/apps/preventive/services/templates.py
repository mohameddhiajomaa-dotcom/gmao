"""Plans préventifs des modèles de machine (lot 16.2).

Modifiables seulement dans un brouillon du modèle, recopiés avec une nouvelle version ; à la
création d'une machine depuis le modèle, chaque ligne devient un plan de la machine (code
`PM-<machine>-T<n>`), première échéance un intervalle après la création. Une ligne « heures de
marche » utilise le compteur d'heures de la machine (créé s'il manque). Une gamme non active est
ignorée : la création de la machine n'échoue jamais pour un plan."""

from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import Meter, TemplateStatus
from apps.assets.services import meters
from apps.common.exceptions import BusinessRuleError
from apps.core.models import LookupValue
from apps.preventive.models import (
    IntervalUnit,
    JobPlanStatus,
    PMPlan,
    TemplatePmPlan,
    TriggerType,
)
from apps.preventive.services import plans, schedule

FIELDS = ("job_plan", "wo_type", "trigger_type", "interval_value", "interval_unit")
FIELDS += ("meter_interval", "lead_time_days")


def _require_draft(template) -> None:
    if template.status != TemplateStatus.DRAFT:
        raise BusinessRuleError(
            _("Seul un brouillon se modifie : créez une nouvelle version."), code="not_draft"
        )


def _validate(row: TemplatePmPlan) -> None:
    errors: dict[str, list[str]] = {}
    if row.job_plan.organisation_id != row.template.organisation_id:
        errors["job_plan"] = [_("Gamme inconnue.")]
    elif row.job_plan.status == JobPlanStatus.OBSOLETE:
        errors["job_plan"] = [_("Cette gamme est obsolète.")]
    if row.trigger_type == TriggerType.TIME:
        if not row.interval_value or row.interval_unit not in IntervalUnit.values:
            errors["interval_value"] = [_("Indiquez un intervalle et une unité.")]
        row.meter_interval = None
    elif row.trigger_type == TriggerType.METER:
        if not row.meter_interval or row.meter_interval <= 0:
            errors["meter_interval"] = [_("Indiquez un nombre d'heures.")]
        row.interval_value, row.interval_unit = None, ""
    else:
        errors["trigger_type"] = [_("Type de déclencheur inconnu.")]
    if row.wo_type_id and row.wo_type.domain != "wo_type":
        errors["wo_type"] = [_("Type d'OT inconnu.")]
    if errors:
        raise ValidationError(errors)


@transaction.atomic
def add_template_plan(template, *, user=None, **fields) -> TemplatePmPlan:
    _require_draft(template)
    row = TemplatePmPlan(template=template, created_by=user, updated_by=user, **fields)
    _validate(row)
    row.save()
    return row


@transaction.atomic
def update_template_plan(row: TemplatePmPlan, *, user=None, **changes) -> TemplatePmPlan:
    _require_draft(row.template)
    for field, value in changes.items():
        setattr(row, field, value)
    row.updated_by = user
    _validate(row)
    row.save()
    return row


@transaction.atomic
def delete_template_plan(row: TemplatePmPlan) -> None:
    _require_draft(row.template)
    row.delete()


def copy_template_plans(source, target, user=None) -> None:
    for row in source.pm_plans.all():
        TemplatePmPlan.objects.create(
            template=target,
            created_by=user,
            updated_by=user,
            **{field: getattr(row, field) for field in FIELDS},
        )


def _hours_meter(machine) -> Meter:
    meter = Meter.objects.filter(asset=machine, meter_type="RUNNING_HOURS").order_by("code").first()
    if meter is None:
        meter = meters.save_meter(
            Meter(
                asset=machine,
                code=f"{machine.code}-H",
                name=_("Heures de marche"),
                meter_type="RUNNING_HOURS",
            )
        )
    return meter


def instantiate_plans(template, machine, created) -> None:
    """Extension de la création de machine (`assets.services.templates.instantiate`)."""
    today = timezone.localdate()
    default_type = (
        LookupValue.objects.filter(
            organisation_id=template.organisation_id,
            domain="wo_type",
            system_category="PREVENTIVE_TIME",
        )
        .order_by("rank")
        .first()
    )
    number = 0
    for row in template.pm_plans.select_related("job_plan", "wo_type"):
        wo_type = row.wo_type or default_type
        if row.job_plan.status != JobPlanStatus.ACTIVE or wo_type is None:
            continue
        number += 1
        if row.trigger_type == TriggerType.TIME:
            trigger = {
                "trigger_type": TriggerType.TIME,
                "interval_value": row.interval_value,
                "interval_unit": row.interval_unit,
                "schedule_mode": "FIXED",
                "anchor_date": schedule.shift(today, row.interval_value, row.interval_unit),
            }
        else:
            meter = _hours_meter(machine)
            trigger = {
                "trigger_type": TriggerType.METER,
                "meter": meter,
                "meter_interval": row.meter_interval,
                "last_meter_value": Decimal(meter.current_value or 0),
            }
        plans.save_plan(
            PMPlan(
                site=machine.site,
                code=f"PM-{machine.code}-T{number}",
                name=f"{row.job_plan.name} · {machine.code}",
                job_plan=row.job_plan,
                asset=machine,
                wo_type=wo_type,
                lead_time_days=row.lead_time_days,
            ),
            triggers=[trigger],
        )
