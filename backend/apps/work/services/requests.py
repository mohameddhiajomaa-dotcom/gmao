"""Demandes d'intervention (SPEC 5) : création par n'importe qui, tri par le responsable
(rejet motivé, fusion d'un doublon, conversion en OT), suivi par le demandeur."""

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Q, QuerySet
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.assets.models import AssetStatus
from apps.common import clock
from apps.common.exceptions import BusinessRuleError
from apps.core.models import EventType, LookupValue
from apps.core.models.numbering import ObjectType
from apps.core.rbac import has_site_perm, users_with_perm
from apps.core.services.notifications import notify
from apps.core.services.numbering import next_code
from apps.work.models import (
    OPEN_STATES,
    AlertMode,
    BaseState,
    RequestSource,
    RequestStatus,
    Urgency,
    WorkOrderStatus,
    WorkRequest,
)
from apps.work.selectors import machine_of

ADD = "work.add_workrequest"


def priority_for(urgency: str, production_stopped: bool) -> int:
    """Priorité de l'OT déduite de la DI (E32) : urgente avec arrêt 1, urgente 2, normale 3,
    basse 4."""
    if urgency == Urgency.URGENT:
        return 1 if production_stopped else 2
    if urgency == Urgency.NORMAL:
        return 3
    return 4


@transaction.atomic
def create_request(
    *,
    user,
    asset=None,
    location=None,
    title: str,
    description: str = "",
    urgency: str = Urgency.NORMAL,
    production_stopped: bool = False,
    source: str = RequestSource.WEB,
    symptom=None,
    pk=None,
) -> WorkRequest:
    errors: dict[str, list[str]] = {}
    target = asset or location
    if target is None:
        raise ValidationError({"asset": [_("Indiquez une machine ou un emplacement.")]})
    site = target.site
    field = "asset" if asset is not None else "location"
    if user.organisation_id is not None and site.organisation_id != user.organisation_id:
        errors[field] = [_("Cible inconnue.")]
    elif not has_site_perm(user, ADD, site.pk):
        errors[field] = [_("Cible inconnue.")]
    if asset is not None and asset.status == AssetStatus.DECOMMISSIONED:
        errors["asset"] = [_("Machine réformée.")]
    if asset is not None and location is not None and location.site_id != asset.site_id:
        errors["location"] = [_("L'emplacement doit être sur le site de la machine.")]
    if not (title or "").strip():
        errors["title"] = [_("Ce champ est obligatoire.")]
    if symptom is not None and (
        symptom.domain != "symptom" or symptom.organisation_id != site.organisation_id
    ):
        errors["symptom"] = [_("Symptôme inconnu.")]
    if pk is not None and WorkRequest.all_objects.filter(pk=pk).exists():
        errors["id"] = [_("Cette demande existe déjà.")]
    if errors:
        raise ValidationError(errors)
    now = clock.now()
    request = WorkRequest.objects.create(
        **({"id": pk} if pk is not None else {}),
        organisation_id=site.organisation_id,
        site=site,
        code=next_code(site.organisation_id, ObjectType.WR, site=site, at=timezone.localdate(now)),
        asset=asset,
        location=location,
        title=title.strip(),
        description=(description or "").strip(),
        urgency=urgency,
        production_stopped=production_stopped,
        symptom=symptom,
        source=source,
        requested_by=user,
        requested_at=now,
        created_by=user,
        updated_by=user,
    )
    from apps.work.services.breakdowns import declare_breakdown

    declare_breakdown(request, user=user)
    alert_on_call(request)
    return request


def _users(employees) -> list:
    return [person.user for person in employees if person.user_id and person.user.is_active]


def alert_on_call(request: WorkRequest, *, at=None) -> None:
    """Règle 16 (lot 13.2) : DI urgente → les chefs des équipes en poste ; sinon la personne
    d'astreinte ; sinon les responsables du site. Retient qui a été prévenu."""
    if request.urgency != Urgency.URGENT:
        return
    from apps.people.services import availability, oncall

    moment = at or request.requested_at
    site = request.site
    present = [
        person
        for person in availability.on_shift(site, moment)
        if not availability.is_absent(person, moment)
    ]
    managers = list(users_with_perm("work.approve_workorder", site.pk, site.organisation_id))
    recipients: list = []
    if present:
        request.alert_mode = AlertMode.ON_SHIFT
        leaders = {
            person.team.leader
            for person in present
            if person.team_id and person.team.leader_id is not None
        }
        recipients = _users(leaders) or _users(present)
    else:
        shift = oncall.current(site, moment)
        if shift is not None:
            request.alert_mode = AlertMode.ON_CALL
            request.alert_employee = shift.employee
            request.alert_phone = shift.phone
            recipients = _users([shift.employee]) or managers
        else:
            request.alert_mode = AlertMode.MANAGERS
            recipients = managers
    request.save(update_fields=["alert_mode", "alert_employee", "alert_phone", "updated_at"])
    target = request.asset.code if request.asset_id else request.location.name
    notify(
        recipients,
        EventType.ON_CALL_URGENT_WR,
        title=_("DI urgente %(code)s : %(target)s") % {"code": request.code, "target": target},
        body=request.title,
        link="/requests",
    )


def _locked(request: WorkRequest) -> WorkRequest:
    return WorkRequest.objects.select_for_update().get(pk=request.pk)


def _release(request: WorkRequest, user) -> None:
    from apps.work.services.breakdowns import on_request_closed

    on_request_closed(request, user=user)


def _ensure_submitted(request: WorkRequest, code: str, message: str) -> None:
    if request.status != RequestStatus.SUBMITTED:
        raise BusinessRuleError(message, code=code)


def _notify_requester(request: WorkRequest, user, title: str, body: str = "") -> None:
    if request.requested_by_id == getattr(user, "pk", None):
        return
    notify(
        [request.requested_by],
        EventType.WR_STATUS,
        title=f"{request.code} : {title}",
        body=body,
        link="/requests",
    )


def _triaged(request: WorkRequest, user, status: str, **fields) -> WorkRequest:
    request.status = status
    request.triaged_by = user
    request.triaged_at = timezone.now()
    request.updated_by = user
    for name, value in fields.items():
        setattr(request, name, value)
    request.save()
    return request


@transaction.atomic
def reject_request(request: WorkRequest, *, user, reason: str) -> WorkRequest:
    request = _locked(request)
    _ensure_submitted(request, "already_triaged", _("Cette demande a déjà été triée."))
    reason = (reason or "").strip()
    if not reason:
        raise ValidationError({"reason": [_("Indiquez le motif du rejet.")]})
    _triaged(request, user, RequestStatus.REJECTED, rejection_reason=reason)
    _notify_requester(request, user, _("demande rejetée"), reason)
    _release(request, user)
    return request


@transaction.atomic
def merge_request(request: WorkRequest, *, into: WorkRequest, user) -> WorkRequest:
    request = _locked(request)
    _ensure_submitted(request, "already_triaged", _("Cette demande a déjà été triée."))
    if into is not None:  # état relu en base : l'objet reçu peut être périmé
        into = WorkRequest.objects.select_for_update().filter(pk=into.pk).first()
    if (
        into is None
        or into.pk == request.pk
        or into.site_id != request.site_id
        or not is_open(into)
    ):
        raise ValidationError({"into": [_("Choisissez une demande ouverte du même site.")]})
    _triaged(request, user, RequestStatus.MERGED, merged_into=into)
    _notify_requester(request, user, _("demande regroupée avec %(code)s") % {"code": into.code})
    _release(request, user)
    return request


def is_open(request: WorkRequest) -> bool:
    """Ouverte : soumise, ou convertie en un OT qui n'est ni clôturé ni annulé."""
    if request.status == RequestStatus.SUBMITTED:
        return True
    work_order = request.work_order
    return (
        request.status == RequestStatus.CONVERTED
        and work_order is not None
        and work_order.base_state in OPEN_STATES
    )


@transaction.atomic
def cancel_request(request: WorkRequest, *, user) -> WorkRequest:
    request = _locked(request)
    _ensure_submitted(
        request, "not_open", _("Seule une demande qui n'a pas encore été triée s'annule.")
    )
    request.status = RequestStatus.CANCELLED
    request.updated_by = user
    request.save()
    _release(request, user)
    return request


def open_requests_filter() -> Q:
    """Filtre des DI ouvertes (voir `is_open`)."""
    return Q(status=RequestStatus.SUBMITTED) | Q(
        status=RequestStatus.CONVERTED, work_order__base_state__in=OPEN_STATES
    )


def similar_requests(request: WorkRequest) -> QuerySet:
    """Autres DI ouvertes sur la même machine (ou ses composants), ou sur le même emplacement."""
    others = WorkRequest.objects.filter(site_id=request.site_id).exclude(pk=request.pk)
    machine = machine_of(request.asset)
    if machine is not None:
        others = others.filter(asset__path__startswith=machine.path)
    elif request.location_id:
        others = others.filter(location_id=request.location_id, asset__isnull=True)
    else:
        return WorkRequest.objects.none()
    return others.filter(open_requests_filter()).order_by("-requested_at")


CONVERT_OVERRIDES = {
    "title",
    "description",
    "priority",
    "wo_type",
    "team",
    "lead_employee",
    "due_date",
}


@transaction.atomic
def convert_request(request: WorkRequest, *, user, **overrides):
    """Convertit la DI en OT correctif pré-rempli. L'OT est « Approuvé » si l'utilisateur peut
    approuver sur le site, sinon « En attente d'approbation » (E32)."""
    from apps.work.services import orders, workflow

    request = _locked(request)
    _ensure_submitted(request, "already_triaged", _("Cette demande a déjà été triée."))
    unknown = set(overrides) - CONVERT_OVERRIDES
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    corrective = (
        LookupValue.objects.filter(
            organisation_id=request.organisation_id,
            domain="wo_type",
            system_category="CORRECTIVE",
            is_active=True,
        )
        .order_by("rank")
        .first()
    )
    fields = {
        "title": request.title,
        "description": request.description,
        "wo_type": corrective,
        "asset": request.asset,
        "location": request.location,
        "priority": priority_for(request.urgency, request.production_stopped),
        "production_stopped": request.production_stopped,
        "downtime_start": request.requested_at if request.production_stopped else None,
        "symptom": request.symptom,
    }
    fields.update({key: value for key, value in overrides.items() if value is not None})
    work_order = orders.create_work_order(user=user, **fields)
    approver = has_site_perm(user, "work.approve_workorder", work_order.site_id)
    state = BaseState.APPROVED if approver else BaseState.WAITING_APPROVAL
    status = (
        WorkOrderStatus.objects.filter(
            organisation_id=request.organisation_id, base_state=state, is_active=True
        )
        .order_by("rank")
        .first()
    )
    work_order = workflow.apply_transition(work_order, to_status=status, user=user)
    _triaged(request, user, RequestStatus.CONVERTED, work_order=work_order)
    _notify_requester(
        request, user, _("prise en charge (%(code)s)") % {"code": work_order.code}, work_order.title
    )
    return work_order


EDITABLE_FIELDS = {"asset", "location", "title", "description", "urgency", "production_stopped"}


@transaction.atomic
def update_request(request: WorkRequest, *, user, **changes) -> WorkRequest:
    """Correction d'une DI pas encore triée : la cible reste sur le site de la demande."""
    request = _locked(request)
    _ensure_submitted(request, "already_triaged", _("Une demande triée ne se modifie plus."))
    unknown = set(changes) - EDITABLE_FIELDS
    if unknown:
        raise ValueError(f"Champs non modifiables : {sorted(unknown)}")
    from apps.work.services import breakdowns

    stopped_before = machine_of(request.asset) if breakdowns.is_urgent_stop(request) else None
    for field, value in changes.items():
        setattr(request, field, value.strip() if field in {"title", "description"} else value)
    errors: dict[str, list[str]] = {}
    if request.asset_id is None and request.location_id is None:
        errors["asset"] = [_("Indiquez une machine ou un emplacement.")]
    if request.asset_id is not None:
        if request.asset.site_id != request.site_id:
            errors["asset"] = [_("La machine doit être sur le site de la demande.")]
        elif request.asset.status == AssetStatus.DECOMMISSIONED:
            errors["asset"] = [_("Machine réformée.")]
    if request.location_id is not None and request.location.site_id != request.site_id:
        errors["location"] = [_("L'emplacement doit être sur le site de la demande.")]
    if not request.title:
        errors["title"] = [_("Ce champ est obligatoire.")]
    if errors:
        raise ValidationError(errors)
    request.updated_by = user
    request.save()
    breakdowns.on_request_edited(request, user=user, before=stopped_before)
    return request
