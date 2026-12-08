"""Ordres de travail (SPEC 6) : création, modification avec verrou optimiste, sous-OT ; effets
et conditions attachés aux états système (registre de `workflow`)."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.translation import gettext as _

from apps.common import clock
from apps.common.exceptions import BusinessRuleError, StaleVersionError
from apps.core.models import EventType
from apps.core.models.numbering import ObjectType
from apps.core.rbac import users_with_perm
from apps.core.services.notifications import notify
from apps.core.services.numbering import next_code
from apps.people.models import EmployeeStatus
from apps.work.models import (
    OPEN_STATES,
    BaseState,
    RequestStatus,
    WorkOrder,
    WorkOrderStatus,
    WorkOrderStatusHistory,
)

EDITABLE_FIELDS = {
    "title",
    "description",
    "wo_type",
    "priority",
    "asset",
    "location",
    "parent",
    "team",
    "lead_employee",
    "planned_start",
    "planned_end",
    "due_date",
    "estimated_hours",
    "production_stopped",
    "downtime_start",
    "downtime_end",
    "requires_loto",
    "requires_permit",
    "ppe",
}


def _initial_status(organisation_id) -> WorkOrderStatus:
    return WorkOrderStatus.objects.get(organisation_id=organisation_id, is_initial=True)


def _validate(wo: WorkOrder) -> None:
    errors: dict[str, list[str]] = {}
    if wo.asset_id is None and wo.location_id is None:
        errors["asset"] = [_("Indiquez une machine, un composant ou un emplacement.")]
    if wo.asset_id is not None and wo.asset.site_id != wo.site_id:
        errors["asset"] = [_("La cible doit être sur le site de l'OT.")]
    if wo.location_id is not None and wo.location.site_id != wo.site_id:
        errors["location"] = [_("L'emplacement doit être sur le site de l'OT.")]
    if wo.team_id is not None and wo.team.site_id != wo.site_id:
        errors["team"] = [_("L'équipe doit être sur le site de l'OT.")]
    lead = wo.lead_employee
    if lead is not None and (lead.site_id != wo.site_id or lead.status != EmployeeStatus.ACTIVE):
        errors["lead_employee"] = [_("Choisissez une personne active du site de l'OT.")]
    if wo.wo_type_id is not None and (
        wo.wo_type.domain != "wo_type" or wo.wo_type.organisation_id != wo.organisation_id
    ):
        errors["wo_type"] = [_("Type d'OT inconnu.")]
    if not 1 <= (wo.priority or 0) <= 5:
        errors["priority"] = [_("La priorité va de 1 à 5.")]
    parent = wo.parent
    if parent is not None:
        if parent.pk == wo.pk or parent.site_id != wo.site_id:
            errors["parent"] = [_("Choisissez un OT du même site.")]
        elif parent.parent_id is not None:
            errors["parent"] = [_("Un sous-OT ne peut pas avoir de sous-OT.")]
        elif parent.base_state not in OPEN_STATES:
            errors["parent"] = [_("L'OT parent est clôturé ou annulé.")]
        elif wo.pk and wo.children.exists():
            errors["parent"] = [_("Un OT qui a des sous-OT ne peut pas devenir un sous-OT.")]
    if wo.planned_start and wo.planned_end and wo.planned_end < wo.planned_start:
        errors["planned_end"] = [_("La fin prévue précède le début prévu.")]
    if wo.downtime_start and wo.downtime_end and wo.downtime_end < wo.downtime_start:
        errors["downtime_end"] = [_("La fin de l'arrêt précède son début.")]
    if not (wo.title or "").strip():
        errors["title"] = [_("Ce champ est obligatoire.")]
    if errors:
        raise ValidationError(errors)


def _refresh_costs(wo: WorkOrder) -> None:
    from apps.work.services import costs

    costs.refresh(wo)


@transaction.atomic
def create_work_order(
    *,
    user,
    title: str,
    wo_type,
    asset=None,
    location=None,
    priority: int = 3,
    parent=None,
    site=None,
    **fields,
) -> WorkOrder:
    target = asset or location
    if target is None:
        raise ValidationError(
            {"asset": [_("Indiquez une machine, un composant ou un emplacement.")]}
        )
    if asset is not None and asset.status == "DECOMMISSIONED":  # audit, défaut 50
        raise ValidationError({"asset": [_("Machine réformée.")]})
    site = target.site
    status = _initial_status(site.organisation_id)
    wo = WorkOrder(
        organisation_id=site.organisation_id,
        site=site,
        title=(title or "").strip(),
        wo_type=wo_type,
        asset=asset,
        location=location,
        priority=priority,
        parent=parent,
        status=status,
        base_state=status.base_state,
        created_by=user,
        updated_by=user,
        **fields,
    )
    if asset is not None and wo.cost_center_id is None:
        # Bloc 3.3 (E59) : l'OT garde sa copie si la machine change ensuite de centre.
        from apps.assets.models import Asset
        from apps.work.selectors import machine_of

        wo.cost_center_id = (
            Asset.all_objects.filter(pk=machine_of(asset).pk)
            .values_list("cost_center_id", flat=True)
            .first()
        )
    _validate(wo)
    wo.code = next_code(site.organisation_id, ObjectType.WO, site=site)
    wo.save()
    WorkOrderStatusHistory.objects.create(work_order=wo, to_status=status, changed_by=user)
    # Bloc 3.1 (E57) : sécurité de la machine recopiée (EPI, habilitations, permis, LOTO).
    from apps.work.services import machine_safety

    machine_safety.apply_to(wo)
    _refresh_costs(wo)
    return wo


def ensure_editable(wo: WorkOrder) -> None:
    if wo.is_locked:
        raise BusinessRuleError(_("Un OT clôturé ou annulé ne se modifie plus."), code="locked")


@transaction.atomic
def update_work_order(wo: WorkOrder, *, expected_version: int, user, **changes) -> WorkOrder:
    unknown = set(changes) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    current = WorkOrder.objects.select_for_update().get(pk=wo.pk)
    ensure_editable(current)
    if current.version != expected_version:
        raise StaleVersionError()
    ppe = changes.pop("ppe", None)
    for field, value in changes.items():
        setattr(current, field, value.strip() if field == "title" else value)
    _validate(current)
    if ppe is not None:
        wrong = [
            row
            for row in ppe
            if row.domain != "ppe" or row.organisation_id != current.organisation_id
        ]
        if wrong:
            raise ValidationError({"ppe_ids": [_("Choisissez des EPI de la liste « EPI ».")]})
    current.version += 1
    current.updated_by = user
    current.save()
    if ppe is not None:
        current.ppe.set(ppe)
    _refresh_costs(current)
    return current


@transaction.atomic
def delete_work_order(wo: WorkOrder, *, user) -> None:
    if wo.base_state != BaseState.DRAFT:
        raise BusinessRuleError(_("Annulez l'OT plutôt que de le supprimer."), code="not_draft")
    wo.delete(user=user)


# Effets à l'entrée des états système (crochets) et conditions (gardes) de ce lot.


def on_in_progress(wo: WorkOrder, user, from_state) -> None:
    changed = []
    if wo.actual_start is None:
        wo.actual_start = clock.now()
        changed.append("actual_start")
    if from_state == BaseState.COMPLETED and wo.actual_end is not None:
        wo.actual_end = None  # reprise : la fin réelle sera celle du prochain « Terminé »
        changed.append("actual_end")
    if from_state == BaseState.COMPLETED and wo.signed_at is not None:
        # Reprise : la signature portait sur un travail terminé (audit, défaut 55).
        from apps.work.services.closure import _clear_signature

        _clear_signature(wo)
        changed += ["signed_by_name", "signed_at", "signature_document"]
    if changed:
        wo.save(update_fields=changed)


def on_completed(wo: WorkOrder, user, from_state) -> None:
    if wo.actual_end is None:
        wo.actual_end = clock.now()
        wo.save(update_fields=["actual_end"])


def on_waiting_approval(wo: WorkOrder, user, from_state) -> None:
    approvers = users_with_perm("work.approve_workorder", wo.site_id, wo.organisation_id)
    notify(
        approvers.exclude(pk=getattr(user, "pk", None)),
        EventType.APPROVAL_REQUIRED,
        title=_("%(code)s à approuver") % {"code": wo.code},
        body=wo.title,
        link=f"/work-orders/{wo.pk}",
    )


def on_closed(wo: WorkOrder, user, from_state) -> None:
    for request in wo.work_requests.filter(status=RequestStatus.CONVERTED):
        request.status = RequestStatus.RESOLVED
        request.updated_by = user
        request.save()
        if request.requested_by_id != getattr(user, "pk", None):
            notify(
                [request.requested_by],
                EventType.WR_STATUS,
                title=_("%(code)s : demande résolue") % {"code": request.code},
                body=wo.title,
                link="/requests",
            )


def open_children_guard(wo: WorkOrder, from_state) -> list[str]:
    if wo.children.filter(base_state__in=OPEN_STATES).exists():
        return [_("Des sous-OT sont encore ouverts.")]
    return []


@transaction.atomic
def update_downtime(
    wo: WorkOrder, *, user, production_stopped: bool, downtime_start=None, downtime_end=None
) -> WorkOrder:
    """Arrêt de production saisi par l'exécutant (onglet Temps & arrêt), sans verrou de version :
    ces trois champs n'appartiennent qu'à ce formulaire."""
    current = WorkOrder.objects.select_for_update().get(pk=wo.pk)
    ensure_editable(current)
    current.production_stopped = production_stopped
    current.downtime_start = downtime_start if production_stopped else None
    current.downtime_end = downtime_end if production_stopped else None
    if downtime_end is not None and downtime_start is None and production_stopped:
        raise ValidationError({"downtime_start": [_("Indiquez le début de l'arrêt.")]})
    _validate(current)
    current.updated_by = user
    current.save(
        update_fields=[
            "production_stopped",
            "downtime_start",
            "downtime_end",
            "updated_by",
            "updated_at",
        ]
    )
    _refresh_costs(current)
    return current
