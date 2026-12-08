"""Lecture du suivi des commandes : date de besoin, retard et risque d'une ligne de BC, calculés
à la lecture (non stockés, écart E38)."""

from datetime import date

from django.db.models import Prefetch, QuerySet
from django.utils import timezone

from apps.purchasing.models import OPEN_ORDER_STATES, PurchaseOrderLine, PurchaseRequestLine

LINE_PREFETCH = (
    "purchase_order__supplier",
    "purchase_order__buyer",
    "purchase_order__site",
    "item",
    "warehouse",
    "work_order",
    Prefetch(
        "request_lines",
        queryset=PurchaseRequestLine.objects.select_related(
            "purchase_request__work_order", "work_order_part__work_order"
        ),
    ),
)


def _planned_start(work_order) -> date | None:
    return timezone.localdate(work_order.planned_start) if work_order.planned_start else None


def needed_on(line: PurchaseOrderLine) -> date | None:
    """Date de besoin : date souhaitée de la ligne, sinon besoin de la DA, sinon début prévu de
    l'OT lié."""
    if line.requested_on:
        return line.requested_on
    request_lines = list(line.request_lines.all())
    dates = [row.purchase_request.needed_by for row in request_lines]
    dates = [day for day in dates if day]
    if dates:
        return min(dates)
    from apps.purchasing.services.tracking import work_orders_of

    starts = [_planned_start(work_order) for work_order in work_orders_of(line)]
    starts = [day for day in starts if day]
    return min(starts) if starts else None


def is_open(line: PurchaseOrderLine) -> bool:
    return (
        line.purchase_order.status in OPEN_ORDER_STATES
        and line.quantity_received < line.quantity_ordered
    )


def decorate(line: PurchaseOrderLine, *, today: date | None = None) -> PurchaseOrderLine:
    """Pose `needed_on`, `late_days` et `is_at_risk` sur la ligne."""
    today = today or timezone.localdate()
    line.needed_on = needed_on(line)
    pending = is_open(line)
    late = (today - line.promised_on).days if pending and line.promised_on else 0
    line.late_days = max(late, 0)
    line.is_at_risk = bool(
        pending and line.expected_on and line.needed_on and line.expected_on > line.needed_on
    )
    return line


def tracked_lines(queryset: QuerySet, *, today: date | None = None) -> list[PurchaseOrderLine]:
    """Lignes de BC avec leur date de besoin, leur retard et leur risque."""
    today = today or timezone.localdate()
    return [decorate(line, today=today) for line in queryset.prefetch_related(*LINE_PREFETCH)]


def supply_for_part(part, *, today: date | None = None) -> PurchaseOrderLine | None:
    """Ligne de BC qui sert une pièce d'OT (pièce → ligne de DA → ligne de BC), hors BC annulé ;
    la plus récente, avec son retard."""
    from apps.purchasing.models import PurchaseOrderStatus

    request_line = (
        PurchaseRequestLine.objects.filter(work_order_part=part, purchase_order_line__isnull=False)
        .exclude(purchase_order_line__purchase_order__status=PurchaseOrderStatus.CANCELLED)
        .select_related("purchase_order_line__purchase_order")
        .order_by("-created_at")
        .first()
    )
    if request_line is None:
        return None
    return decorate(request_line.purchase_order_line, today=today)


# Risques d'approvisionnement (règle 11, lot 11.3, E42).

LONG_LEAD_DAYS = 60


def _source_rows(organisation):
    """Conditions actives de fournisseurs non bloqués, par article, le principal d'abord."""
    from apps.core.models.companies import CompanyStatus
    from apps.purchasing.models import SupplierItem

    return (
        SupplierItem.objects.filter(
            item__organisation=organisation,
            item__deleted_at__isnull=True,
            is_active=True,
            supplier__deleted_at__isnull=True,
        )
        .exclude(supplier__status=CompanyStatus.BLOCKED)
        .select_related("supplier")
        .order_by("item_id", "preference_rank", "supplier__name")
    )


def _item_row(item, **extra) -> dict:
    return {
        "item": item.pk,
        "item_code": item.code,
        "item_name": item.name,
        "criticality": item.criticality,
        "is_strategic": item.is_strategic,
        **extra,
    }


def supply_risks(organisation, *, site_ids=None) -> dict:
    """Pièces vitales à source unique (règle 11) ; pièces vitales sans fournisseur agréé ;
    articles dont le délai du fournisseur principal dépasse 60 jours. `site_ids` : articles en
    stock sur ces sites ou sans stock nulle part (les autres ne regardent pas l'utilisateur)."""
    from django.db.models import Exists, OuterRef, Q

    from apps.core.models.companies import CompanyStatus
    from apps.inventory.models import Item, ItemCriticality, ItemStock

    items = Item.objects.filter(organisation=organisation, deleted_at__isnull=True)
    if site_ids is not None:
        stocked_here = ItemStock.objects.filter(
            item=OuterRef("pk"), warehouse__site_id__in=list(site_ids)
        )
        stocked = ItemStock.objects.filter(item=OuterRef("pk"))
        items = items.filter(Q(Exists(stocked_here)) | ~Q(Exists(stocked)))
    items = {item.pk: item for item in items.order_by("code")}
    sources: dict = {}
    for row in _source_rows(organisation):
        if row.item_id in items:
            sources.setdefault(row.item_id, []).append(row)
    single, unapproved, long_lead = [], [], []
    for item_id, item in items.items():
        rows = sources.get(item_id, [])
        if item.criticality == ItemCriticality.VITAL:
            if len(rows) == 1:
                supplier = rows[0].supplier
                single.append(
                    _item_row(
                        item,
                        supplier=supplier.pk,
                        supplier_name=supplier.name,
                        is_import=supplier.is_import,
                    )
                )
            if not any(row.supplier.status == CompanyStatus.APPROVED for row in rows):
                unapproved.append(_item_row(item, suppliers=len(rows)))
        if rows:
            main = rows[0]
            lead = main.lead_time_days or main.supplier.total_lead_time_days or 0
            if lead > LONG_LEAD_DAYS:
                long_lead.append(
                    _item_row(
                        item,
                        supplier=main.supplier.pk,
                        supplier_name=main.supplier.name,
                        lead_time_days=lead,
                        is_import=main.supplier.is_import,
                    )
                )
    return {
        "single_source": single,
        "no_approved_supplier": unapproved,
        "long_lead_time": long_lead,
    }
