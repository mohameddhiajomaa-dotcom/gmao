"""Action d'AMDEC → plan préventif « en un clic » (SPEC 12, lot 22.1, E77, choix 6).

Le plan préventif exige une gamme active, une cible du site, un type d'OT, un déclencheur et un
code unique : la boîte de l'écran pré-remplit tout ; ce service crée la gamme (une opération :
l'action préconisée, activée) ou reprend une gamme active, puis le plan calendaire sur
l'équipement de l'AMDEC (une AMDEC générique demande un équipement de son type)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.translation import gettext as _
from rest_framework.exceptions import PermissionDenied

from apps.common.exceptions import BusinessRuleError
from apps.core.models import LookupValue
from apps.core.rbac import has_site_perm
from apps.preventive.models import JobPlan, JobPlanStatus, PMPlan, TriggerType
from apps.preventive.services import job_plans, plans
from apps.reliability.models import ActionStatus, FmeaLine, FmeaStatus
from apps.reliability.services.fmeas import can_write

DEFAULT_INTERVAL = (6, "MONTH")
CODE_LENGTH = 30


def _free_code(base: str, taken) -> str:
    """`base`, sinon `base-2`, `base-3`… (codes limités à 30 caractères)."""
    base = base[:CODE_LENGTH]
    candidate, index = base, 1
    while taken(candidate):
        index += 1
        suffix = f"-{index}"
        candidate = f"{base[: CODE_LENGTH - len(suffix)]}{suffix}"
    return candidate


def _target(fmea, asset):
    if fmea.asset_id is not None:
        if asset is not None and asset.pk != fmea.asset_id:
            raise ValidationError({"asset": [_("Le plan porte sur l'équipement de l'AMDEC.")]})
        return fmea.asset
    if asset is None:
        raise ValidationError(
            {"asset": [_("AMDEC générique : choisissez l'équipement du plan préventif.")]}
        )
    if asset.asset_class_id != fmea.asset_class_id or asset.site.organisation_id != (
        fmea.organisation_id
    ):
        raise ValidationError(
            {
                "asset": [
                    _("Choisissez un équipement du type de l'AMDEC (%(type)s).")
                    % {"type": fmea.asset_class.name}
                ]
            }
        )
    return asset


@transaction.atomic
def to_pm_plan(
    line: FmeaLine,
    *,
    user,
    asset=None,
    job_plan: JobPlan | None = None,
    interval_value: int = DEFAULT_INTERVAL[0],
    interval_unit: str = DEFAULT_INTERVAL[1],
    anchor_date=None,
    job_plan_code: str | None = None,
    plan_code: str | None = None,
    plan_name: str | None = None,
) -> PMPlan:
    line = FmeaLine.objects.select_for_update(of=("self",)).select_related("fmea").get(pk=line.pk)
    fmea = line.fmea
    if fmea.status == FmeaStatus.ARCHIVED:
        raise BusinessRuleError(_("Une AMDEC archivée ne se modifie plus."), code="archived")
    if line.pm_plan_id is not None:
        raise BusinessRuleError(
            _("Cette action a déjà son plan préventif."), code="already_converted"
        )
    if not line.recommended_action:
        raise ValidationError({"recommended_action": [_("La ligne n'a pas d'action préconisée.")]})
    target = _target(fmea, asset)
    site_id = target.site_id
    if not can_write(user, fmea) or not has_site_perm(user, "preventive.add_pmplan", site_id):
        raise PermissionDenied(_("Vous ne pouvez pas créer de plan préventif sur ce site."))
    if job_plan is None and not has_site_perm(user, "preventive.add_jobplan", site_id):
        raise PermissionDenied(_("Vous ne pouvez pas créer de gamme."))
    if job_plan is not None and (
        job_plan.status != JobPlanStatus.ACTIVE or job_plan.organisation_id != fmea.organisation_id
    ):
        raise ValidationError({"job_plan": [_("Choisissez une gamme active.")]})
    name = (plan_name or line.recommended_action).strip()[:200]
    if job_plan is None:
        code = _free_code(
            job_plan_code or f"{fmea.code}-L{line.sequence}",
            lambda value: JobPlan.all_objects.filter(
                organisation_id=fmea.organisation_id, code__iexact=value
            ).exists(),
        )
        job_plan = job_plans.save_job_plan(
            JobPlan(
                organisation_id=fmea.organisation_id,
                code=code,
                name=name,
                description=_("Issue de l'AMDEC %(code)s rév. %(revision)s, ligne %(line)s.")
                % {"code": fmea.code, "revision": fmea.revision, "line": line.sequence},
                asset_class=target.asset_class,
            ),
            tasks=[{"description": line.recommended_action}],
            parts=[],
            skills=[],
            actor=user,
        )
        job_plans.activate(job_plan, actor=user)
    preventive = (
        LookupValue.objects.filter(
            organisation_id=fmea.organisation_id, domain="wo_type", code="PREV"
        ).first()
        or LookupValue.objects.filter(
            organisation_id=fmea.organisation_id,
            domain="wo_type",
            system_category="PREVENTIVE_TIME",
        ).first()
    )
    code = _free_code(
        plan_code or f"PM-{target.code}-A{line.sequence}",
        lambda value: PMPlan.all_objects.filter(site_id=site_id, code__iexact=value).exists(),
    )
    plan = plans.save_plan(
        PMPlan(
            site_id=site_id,
            code=code,
            name=name,
            job_plan=job_plan,
            asset=target,
            wo_type=preventive,
        ),
        triggers=[
            {
                "trigger_type": TriggerType.TIME,
                "interval_value": interval_value,
                "interval_unit": interval_unit,
                "anchor_date": anchor_date or timezone.localdate(),
            }
        ],
        actor=user,
    )
    line.pm_plan = plan
    line.action_status = ActionStatus.DONE
    line.updated_by = user
    line.save(update_fields=["pm_plan", "action_status", "updated_by", "updated_at"])
    return plan
