"""Règle 2 (E33) : une DI urgente avec arrêt de production met la machine « En panne » ; elle
repasse « En service » quand plus rien d'ouvert ne la déclare à l'arrêt (clôture ou annulation de
l'OT, rejet ou annulation de la DI), et seulement si personne n'a changé son statut entre-temps."""

from django.utils.translation import gettext as _

from apps.assets.models import Asset, AssetStatus
from apps.assets.services.status import change_status
from apps.work.models import OPEN_STATES, RequestStatus, Urgency, WorkOrder, WorkRequest
from apps.work.selectors import machine_of


def is_urgent_stop(request: WorkRequest) -> bool:
    return (
        request.urgency == Urgency.URGENT
        and request.production_stopped
        and request.asset_id is not None
    )


def declare_breakdown(request: WorkRequest, *, user) -> None:
    if not is_urgent_stop(request):
        return
    machine = machine_of(request.asset)
    if machine.status in {AssetStatus.BROKEN_DOWN, AssetStatus.DECOMMISSIONED}:
        return
    change_status(machine, AssetStatus.BROKEN_DOWN, f"{request.code} : {request.title}", user=user)


def _still_stopped(machine: Asset) -> bool:
    requests = WorkRequest.objects.filter(
        asset__path__startswith=machine.path,
        status=RequestStatus.SUBMITTED,
        urgency=Urgency.URGENT,
        production_stopped=True,
    )
    orders = WorkOrder.objects.filter(
        asset__path__startswith=machine.path,
        base_state__in=OPEN_STATES,
        production_stopped=True,
    )
    return requests.exists() or orders.exists()


def release_machine(machine: Asset | None, *, user, reason: str) -> None:
    if machine is None:
        return
    machine = Asset.objects.get(pk=machine.pk)
    if machine.status != AssetStatus.BROKEN_DOWN or _still_stopped(machine):
        return
    change_status(machine, AssetStatus.IN_SERVICE, reason, user=user)


def on_request_closed(request: WorkRequest, *, user) -> None:
    """DI rejetée, fusionnée ou annulée : la panne qu'elle avait déclarée peut être levée."""
    if not is_urgent_stop(request):
        return
    status = request.get_status_display()
    release_machine(
        machine_of(request.asset),
        user=user,
        reason=_("%(code)s %(status)s") % {"code": request.code, "status": status.lower()},
    )


def _declares_stop(work_order) -> bool:
    """L'OT déclare un arrêt : lui-même, ou une DI urgente avec arrêt qui lui est rattachée. Un
    autre OT (graissage, préventif…) ne lève pas une panne posée à la main."""
    return (
        work_order.production_stopped
        or work_order.work_requests.filter(urgency=Urgency.URGENT, production_stopped=True).exists()
    )


def on_request_edited(request: WorkRequest, *, user, before: Asset | None) -> None:
    """DI corrigée avant le tri : `before` est la machine qu'elle déclarait à l'arrêt (ou None)."""
    declare_breakdown(request, user=user)
    now = machine_of(request.asset) if is_urgent_stop(request) else None
    if before is not None and (now is None or now.pk != before.pk):
        release_machine(before, user=user, reason=_("%(code)s modifiée") % {"code": request.code})


def on_work_order_closed(work_order, user, from_state) -> None:
    if not _declares_stop(work_order):
        return
    release_machine(
        machine_of(work_order.asset),
        user=user,
        reason=_("Clôture de %(code)s") % {"code": work_order.code},
    )


def on_work_order_cancelled(work_order, user, from_state) -> None:
    if not _declares_stop(work_order):
        return
    release_machine(
        machine_of(work_order.asset),
        user=user,
        reason=_("%(code)s annulé") % {"code": work_order.code},
    )


def stopped_machines(organisation):
    """Machines en panne de l'organisation (indicateurs du lot 7)."""
    return Asset.objects.filter(
        site__organisation=organisation, node_type="MACHINE", status=AssetStatus.BROKEN_DOWN
    )
