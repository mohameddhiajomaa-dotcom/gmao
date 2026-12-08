"""Widgets d'accueil du stock et des achats (lot 12.2, E45), au format commun des widgets
(`analytics.widgets`) : `{code, total, items, values}`.

Types d'éléments : `spare_part` (fiche de la pièce), `purchase_request` (DA), `purchase_order`
(BC), `stock_count` (inventaire). Les fonctions utilisent les aides du registre par le module
(`base.…`) : le registre importe ce module."""

from datetime import date, datetime, time, timedelta

from django.db.models import Case, Exists, F, IntegerField, OuterRef, Q, Value, When
from django.db.models.functions import Coalesce
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.analytics import widgets as base
from apps.analytics.services import filters as flt
from apps.core.models import SiteMembership
from apps.inventory.models import ItemCriticality, ItemStock, StockCount, Warehouse
from apps.inventory.models.counts import OPEN_STATUSES
from apps.inventory.selectors import below_thresholds
from apps.inventory.services import counts
from apps.purchasing.models import (
    AUTO_ORIGINS,
    OPEN_ORDER_STATES,
    ApprovalRule,
    PurchaseOrderLine,
    PurchaseRequest,
    PurchaseRequestLine,
    PurchaseRequestStatus,
    RequestPriority,
)
from apps.purchasing.selectors import supply_risks, tracked_lines
from apps.purchasing.services import approvals, quality

VIEW_STOCK = "inventory.view_itemstock"
VIEW_RECEIPT = "purchasing.view_receipt"
VIEW_COUNT = "inventory.view_stockcount"
SOON_DAYS = 7


def _qty(value) -> str:
    return f"{value.normalize():f}"


def _moment(day: date | None, user) -> datetime | None:
    """Date du jour → début de journée dans le fuseau de l'organisation (champ `date`)."""
    if day is None:
        return None
    return datetime.combine(day, time.min, tzinfo=base._tz(user))


def _item(id, kind, code, title, detail, *, state="", color="", date=None, overdue=False) -> dict:
    return {
        "id": id,
        "kind": kind,
        "code": code,
        "title": title,
        "detail": detail,
        "state": state,
        "state_label": "",
        "color": color,
        "date": date,
        "overdue": overdue,
    }


# Magasinier


def stock_alerts(user, filters) -> dict:
    """Lignes sous le stock de sécurité (pièces vitales d'abord), puis sous le point de
    commande."""
    lines = (
        below_thresholds(
            ItemStock.objects.filter(
                warehouse__site_id__in=base._site_ids(user, VIEW_STOCK, filters),
                item__deleted_at__isnull=True,
            )
        )
        .annotate(
            vital=Case(
                When(item__criticality=ItemCriticality.VITAL, then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            )
        )
        .select_related("item", "warehouse", "replenishment")
        .order_by("-is_below_safety_stock", "-vital", "item__code", "warehouse__code")
    )
    items = []
    for line in lines[: base.LIMIT]:
        policy = line.replenishment
        if line.is_below_safety_stock:
            detail = _("Disponible %(available)s · SS %(threshold)s · %(warehouse)s")
            threshold, state, color = policy.safety_stock, "SAFETY", "red"
        else:
            detail = _("Disponible %(available)s · PC %(threshold)s · %(warehouse)s")
            threshold, state, color = policy.reorder_point, "REORDER", "amber"
        items.append(
            _item(
                line.item_id,
                "spare_part",
                line.item.code,
                line.item.name,
                detail
                % {
                    "available": _qty(line.qty_available),
                    "threshold": _qty(threshold),
                    "warehouse": line.warehouse.code,
                },
                state=state,
                color=color,
            )
        )
    values = [
        base._value(
            "below_safety_stock",
            _("Sous le stock de sécurité"),
            lines.filter(is_below_safety_stock=True).count(),
        ),
        base._value(
            "below_reorder_point",
            _("Sous le point de commande"),
            lines.filter(is_below_reorder_point=True).count(),
        ),
    ]
    return base._result("stock_alerts", lines.count(), items, values)


def _open_lines(site_ids):
    return PurchaseOrderLine.objects.filter(
        purchase_order__site_id__in=site_ids,
        purchase_order__status__in=OPEN_ORDER_STATES,
    ).exclude(quantity_received__gte=F("quantity_ordered"))


def expected_receipts(user, filters) -> dict:
    """Lignes de BC ouvertes attendues d'ici 7 jours ou en retard, par date."""
    today = timezone.localdate()
    rows = (
        _open_lines(base._site_ids(user, VIEW_RECEIPT, filters))
        .annotate(arrival=Coalesce("expected_on", "promised_on"))
        .filter(arrival__lte=today + timedelta(days=SOON_DAYS))
        .select_related("purchase_order__supplier", "item")
        .order_by("arrival", "purchase_order__code")
    )
    items = []
    for line in rows[: base.LIMIT]:
        order = line.purchase_order
        title = line.item.name if line.item_id else line.description
        items.append(
            _item(
                order.pk,
                "purchase_order",
                order.code,
                title,
                _("Reste %(quantity)s · %(supplier)s")
                % {"quantity": _qty(line.remaining), "supplier": order.supplier.name},
                date=_moment(line.arrival, user),
                overdue=line.arrival < today,
            )
        )
    late = rows.filter(arrival__lt=today).count()
    total = rows.count()
    values = [
        base._value("late", _("En retard"), late),
        base._value("this_week", _("Cette semaine"), total - late),
    ]
    return base._result("expected_receipts", total, items, values)


def counts_to_do(user, filters) -> dict:
    """Inventaires brouillon, en cours ou comptés (à valider) ; lignes dues au tournant."""
    today = timezone.localdate()
    site_ids = base._site_ids(user, VIEW_COUNT, filters)
    rows = (
        StockCount.objects.filter(warehouse__site_id__in=site_ids, status__in=OPEN_STATUSES)
        .select_related("warehouse")
        .order_by(F("planned_on").asc(nulls_last=True), "code")
    )
    items = [
        _item(
            row.pk,
            "stock_count",
            row.code,
            f"{row.warehouse.code} · {row.get_mode_display()}",
            row.get_status_display(),
            state=row.status,
            date=_moment(row.planned_on, user),
            overdue=row.planned_on is not None and row.planned_on < today,
        )
        for row in rows[: base.LIMIT]
    ]
    due = sum(
        len(counts.due_lines(warehouse, today=today))
        for warehouse in Warehouse.objects.filter(site_id__in=site_ids, is_active=True)
    )
    values = [base._value("due_lines", _("Lignes dues au tournant"), due)]
    return base._result("counts_to_do", rows.count(), items, values)


# Acheteur, responsable maintenance, direction

CHANGE_REQUEST = "purchasing.change_purchaserequest"
VIEW_ORDER = "purchasing.view_purchaseorder"
VIEW_SUPPLIER = "purchasing.view_supplieritem"


def _request_item(request) -> dict:
    urgent = request.priority == RequestPriority.URGENT
    return _item(
        request.pk,
        "purchase_request",
        request.code,
        request.get_origin_display(),
        request.get_status_display(),
        state=request.status,
        color="red" if urgent else "",
        date=request.created_at,
    )


def purchase_requests_to_process(user, filters) -> dict:
    """DA automatiques en brouillon (à vérifier puis soumettre) et DA approuvées dont une ligne
    n'est pas encore commandée ; urgentes d'abord."""
    unordered = PurchaseRequestLine.objects.filter(
        purchase_request=OuterRef("pk"), purchase_order_line__isnull=True
    )
    auto = Q(status=PurchaseRequestStatus.DRAFT, origin__in=AUTO_ORIGINS)
    approved = Q(status=PurchaseRequestStatus.APPROVED) & Q(Exists(unordered))
    rows = (
        PurchaseRequest.objects.filter(
            site_id__in=base._site_ids(user, CHANGE_REQUEST, filters), deleted_at__isnull=True
        )
        .filter(auto | approved)
        .annotate(
            urgent=Case(
                When(priority=RequestPriority.URGENT, then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            )
        )
        .order_by("-urgent", "created_at", "code")
    )
    items = [_request_item(row) for row in rows[: base.LIMIT]]
    values = [
        base._value("auto_drafts", _("Brouillons automatiques"), rows.filter(auto).count()),
        base._value(
            "approved_to_order",
            _("Approuvées à commander"),
            rows.filter(status=PurchaseRequestStatus.APPROVED).count(),
        ),
    ]
    return base._result("purchase_requests_to_process", rows.count(), items, values)


def holds_an_approval_level(user) -> bool:
    organisation_id = getattr(user, "organisation_id", None)
    if organisation_id is None:
        return False
    roles = ApprovalRule.objects.filter(organisation_id=organisation_id).values("role_id")
    return SiteMembership.objects.filter(user=user, role_id__in=roles).exists()


def purchase_request_approvals(user, filters) -> dict:
    """DA soumises que l'utilisateur peut approuver à leur niveau courant."""
    rows = PurchaseRequest.objects.filter(
        organisation_id=user.organisation_id,
        status=PurchaseRequestStatus.SUBMITTED,
        deleted_at__isnull=True,
    ).order_by("created_at", "code")
    if filters.sites:
        rows = rows.filter(site_id__in=filters.sites)
    mine = [row for row in rows if approvals.can_approve(user, row)]
    return base._result(
        "purchase_request_approvals",
        len(mine),
        [_request_item(row) for row in mine[: base.LIMIT]],
    )


def late_orders(user, filters) -> dict:
    """Lignes de BC en retard (les plus en retard d'abord), puis à risque (arrivée prévue après la
    date de besoin)."""
    lines = tracked_lines(
        _open_lines(base._site_ids(user, VIEW_ORDER, filters)).order_by("purchase_order__code")
    )
    late = sorted((line for line in lines if line.late_days > 0), key=lambda line: -line.late_days)
    risky = sorted(
        (line for line in lines if line.late_days == 0 and line.is_at_risk),
        key=lambda line: line.needed_on,
    )
    items = []
    for line in (late + risky)[: base.LIMIT]:
        order = line.purchase_order
        if line.late_days > 0:
            detail = _("%(days)s j de retard · %(supplier)s")
        else:
            detail = _("À risque : besoin le %(needed)s · %(supplier)s")
        items.append(
            _item(
                order.pk,
                "purchase_order",
                order.code,
                line.item.name if line.item_id else line.description,
                detail
                % {
                    "days": line.late_days,
                    "needed": line.needed_on.strftime("%d/%m") if line.needed_on else "",
                    "supplier": order.supplier.name,
                },
                state="LATE" if line.late_days > 0 else "AT_RISK",
                color="red" if line.late_days > 0 else "amber",
                date=_moment(line.expected_on or line.promised_on, user),
                overdue=line.late_days > 0,
            )
        )
    values = [
        base._value("late", _("En retard"), len(late)),
        base._value("at_risk", _("À risque"), len(risky)),
    ]
    return base._result("late_orders", len(late) + len(risky), items, values)


def supply_risks_widget(user, filters) -> dict:
    """Pièces vitales à source unique (règle 11), puis sans fournisseur agréé."""
    risks = supply_risks(user.organisation, site_ids=base._site_ids(user, VIEW_SUPPLIER, filters))
    rows, seen = [], set()
    for row, detail in [
        (row, _("Source unique : %(supplier)s") % {"supplier": row["supplier_name"]})
        for row in risks["single_source"]
    ] + [(row, _("Sans fournisseur agréé")) for row in risks["no_approved_supplier"]]:
        if row["item"] in seen:
            continue
        seen.add(row["item"])
        rows.append(_item(row["item"], "spare_part", row["item_code"], row["item_name"], detail))
    values = [
        base._value("single_source", _("Sources uniques"), len(risks["single_source"])),
        base._value(
            "no_approved_supplier", _("Sans fournisseur agréé"), len(risks["no_approved_supplier"])
        ),
        base._value("long_lead_time", _("Délais longs"), len(risks["long_lead_time"])),
    ]
    return base._result("supply_risks", len(rows), rows[: base.LIMIT], values)


def supplier_on_time(user, filters) -> dict:
    """Ponctualité et conformité des réceptions sur la période (12 mois glissants par défaut)."""
    tz = base._tz(user)
    now = timezone.now()
    period = flt.bounds(filters, tz=tz, now=now)
    if period is None:
        end = now.astimezone(tz).date()
        start = end - timedelta(days=365)
    else:
        start = period[0].astimezone(tz).date()
        end = (period[1] - timedelta(microseconds=1)).astimezone(tz).date()
    rows = list(
        quality.receipt_lines(
            start=start, end=end, site_ids=base._site_ids(user, VIEW_RECEIPT, filters)
        )
    )
    metrics = quality.receipt_metrics(rows)
    values = [
        base._value("on_time_rate", _("Ponctualité"), metrics["on_time_rate"], "%"),
        base._value("conformity_rate", _("Conformité"), metrics["conformity_rate"], "%"),
        base._value("received_lines", _("Lignes reçues"), metrics["received_lines"]),
    ]
    return base._result("supplier_on_time", metrics["received_lines"], [], values)
