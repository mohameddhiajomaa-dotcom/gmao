from django.utils.translation import get_language, gettext_lazy

from apps.core.rbac import site_access
from apps.core.services import search
from apps.work.models import WorkOrder

VIEW = "work.view_workorder"


def visible_work_orders(user):
    rows = WorkOrder.objects.select_related("status", "asset", "location")
    if user.is_superuser and user.organisation_id is None:
        return rows
    rows = rows.filter(organisation_id=user.organisation_id)
    access = site_access(user, VIEW)
    return rows if access.all_sites else rows.filter(site_id__in=access.site_ids)


def _result(wo: WorkOrder) -> dict:
    target = wo.asset.code if wo.asset_id else (wo.location.name if wo.location_id else "")
    return {
        "id": str(wo.id),
        "code": wo.code,
        "label": wo.title,
        "sublabel": " · ".join(
            part for part in (wo.status.label_for(get_language()), target) if part
        ),
        "link": f"/work-orders/{wo.id}",
    }


def register_search() -> None:
    search.register(
        search.SearchProvider(
            type="work_orders",
            label=gettext_lazy("Ordres de travail"),
            permission=VIEW,
            queryset=visible_work_orders,
            fields=("code", "title"),
            to_result=_result,
        )
    )
