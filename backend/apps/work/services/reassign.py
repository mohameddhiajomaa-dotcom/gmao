"""Règle 15 : une absence signale les affectations d'OT déjà planifiées sur la période, à
réaffecter, et prévient les planificateurs du site (lot 13.1). Écouteur inscrit auprès de
`people.services.absences` dans `WorkConfig.ready`."""

from datetime import timedelta
from zoneinfo import ZoneInfo

from django.utils.translation import gettext as _

from apps.core.models import EventType
from apps.core.rbac import users_with_perm
from apps.core.services.notifications import notify
from apps.people.models import Absence
from apps.work.models import BaseState, WorkOrderAssignment

FINISHED = (BaseState.COMPLETED, BaseState.CLOSED, BaseState.CANCELLED)


def _open_assignments(employee_id):
    return (
        WorkOrderAssignment.objects.filter(
            employee_id=employee_id,
            scheduled_start__isnull=False,
            scheduled_end__isnull=False,
        )
        .exclude(work_order__base_state__in=FINISHED)
        .select_related("work_order")
    )


def reason_for(absence: Absence) -> str:
    zone = ZoneInfo(absence.employee.site.timezone or "Africa/Tunis")
    first = absence.starts_at.astimezone(zone).date()
    last = (absence.ends_at - timedelta(microseconds=1)).astimezone(zone).date()
    return _("Absence du %(start)s au %(end)s") % {
        "start": first.strftime("%d/%m"),
        "end": last.strftime("%d/%m"),
    }


def overlaps_absence(employee_id, start, end) -> bool:
    return Absence.objects.filter(
        employee_id=employee_id, starts_at__lt=end, ends_at__gt=start
    ).exists()


def flag_assignments(absence: Absence, removed: bool) -> list[WorkOrderAssignment]:
    rows = _open_assignments(absence.employee_id)
    for row in rows.filter(to_reassign=True):
        if not overlaps_absence(absence.employee_id, row.scheduled_start, row.scheduled_end):
            row.to_reassign = False
            row.to_reassign_reason = ""
            row.save(update_fields=["to_reassign", "to_reassign_reason", "updated_at"])
    if removed:
        return []
    touched = list(
        rows.filter(scheduled_start__lt=absence.ends_at, scheduled_end__gt=absence.starts_at)
    )
    reason = reason_for(absence)
    employee = absence.employee
    for row in touched:
        newly = not row.to_reassign
        row.to_reassign = True
        row.to_reassign_reason = reason
        row.save(update_fields=["to_reassign", "to_reassign_reason", "updated_at"])
        if not newly:
            continue
        work_order = row.work_order
        notify(
            users_with_perm("work.plan_workorder", work_order.site_id, work_order.organisation_id),
            EventType.ABSENCE_REASSIGN,
            title=_("%(code)s : intervenant absent") % {"code": work_order.code},
            body=f"{employee.full_name} — {reason}",
            link=f"/work-orders/{work_order.pk}",
        )
    return touched
