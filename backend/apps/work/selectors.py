"""Lectures partagées par les services et les vues de `work`."""

from django.db.models import Q, QuerySet

from apps.assets.models import Asset
from apps.core.rbac import has_perm_somewhere, has_site_perm, site_access

VIEW_REQUESTS = "work.view_workrequest"
VIEW_OWN_REQUESTS = "work.view_own_workrequest"
TRIAGE = "work.triage_workrequest"


def machine_of(asset: Asset | None) -> Asset | None:
    """La machine d'un actif : la racine de son arbre (l'actif lui-même s'il est la racine)."""
    if asset is None:
        return None
    ancestor_ids = asset.ancestor_ids
    if not ancestor_ids:
        return asset
    return Asset.all_objects.get(pk=ancestor_ids[0])


def visible_requests(user) -> QuerySet:
    """DI que `user` peut lire : celles de ses sites (`view_workrequest`) et les siennes
    (`view_own_workrequest`)."""
    from apps.work.models import WorkRequest

    rows = WorkRequest.objects.all()
    if user.is_superuser and user.organisation_id is None:
        return rows
    rows = rows.filter(organisation_id=user.organisation_id)
    access = site_access(user, VIEW_REQUESTS)
    if access.all_sites:
        return rows
    visible = Q(site_id__in=access.site_ids)
    if has_perm_somewhere(user, VIEW_OWN_REQUESTS):
        visible |= Q(requested_by=user)
    return rows.filter(visible)


def can_read_requests(user) -> bool:
    return has_perm_somewhere(user, VIEW_REQUESTS) or has_perm_somewhere(user, VIEW_OWN_REQUESTS)


def can_triage(user, request) -> bool:
    return has_site_perm(user, TRIAGE, request.site_id)


def can_cancel(user, request) -> bool:
    from apps.work.models import RequestStatus

    if request.status != RequestStatus.SUBMITTED:
        return False
    return request.requested_by_id == user.pk or can_triage(user, request)


def request_attachment_access(user, request, write: bool) -> bool:
    """Photos d'une DI : lues par qui voit la DI ; ajoutées par le trieur, ou par le demandeur
    tant qu'elle n'est pas triée."""
    if not visible_requests(user).filter(pk=request.pk).exists():
        return False
    if not write:
        return True
    return can_cancel(user, request) or can_triage(user, request)


def work_order_attachment_access(user, work_order, write: bool) -> bool:
    from apps.work.permissions import can_change, can_execute

    if not has_site_perm(user, "work.view_workorder", work_order.site_id):
        return False
    if not write:
        return True
    return not work_order.is_locked and (
        can_change(user, work_order) or can_execute(user, work_order)
    )


def employee_history(employee) -> str | None:
    """Contrôle de la règle 17 (lot 5.1) : une personne liée à des OT ne se supprime pas."""
    from django.utils.translation import gettext as _

    from apps.work.models import TimeEntry, WorkOrder, WorkOrderAssignment

    linked = (
        WorkOrder.all_objects.filter(lead_employee=employee).exists()
        or WorkOrderAssignment.objects.filter(employee=employee).exists()
        or TimeEntry.objects.filter(employee=employee).exists()
    )
    return _("Cette personne est liée à des OT.") if linked else None
