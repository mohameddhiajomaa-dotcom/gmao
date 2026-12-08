"""Widgets de l'accueil (SPEC 14, E35) : registre, conditions d'accès, modèles par rôle et
données.

Chaque widget dit s'il est accessible à l'utilisateur (`available`) et rend ses données au format
commun `{code, total, items, values}` : `items` (10 au plus) sont des OT, des DI, des machines ou
des pièces à préparer ; `values` sont des chiffres clés (unité « h », « % » pour un ratio de 0 à 1,
« TND » ou rien)."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import (
    Case,
    Count,
    DecimalField,
    F,
    IntegerField,
    OuterRef,
    Q,
    QuerySet,
    Subquery,
    Sum,
    Value,
    When,
)
from django.db.models.functions import Coalesce, Substr
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _
from django.utils.translation import gettext_lazy as _lazy

from apps.analytics.services import costs, reliability
from apps.analytics.services import filters as flt
from apps.analytics.services.filters import WidgetFilters
from apps.analytics.services.scope import ROOT_LENGTH, Scope, labor_visible
from apps.core.rbac import has_perm_somewhere, writable_sites
from apps.people.models import Employee, Team
from apps.work.models import (
    OPEN_STATES,
    BaseState,
    RequestStatus,
    TimeEntry,
    Urgency,
    WorkOrder,
    WorkOrderAssignment,
    WorkOrderPart,
    WorkRequest,
)
from apps.work.services.breakdowns import stopped_machines
from apps.work.services.cost_visibility import mask_block

LIMIT = 10
READ_WO = "work.view_workorder"
BACKLOG_STATES = (
    BaseState.APPROVED,
    BaseState.PLANNED,
    BaseState.WAITING_PARTS,
    BaseState.IN_PROGRESS,
)
TO_PREPARE_STATES = (BaseState.APPROVED, BaseState.PLANNED)
VIEW_ON_CALL = "people.view_oncallshift"
VIEW_CERTIFICATION = "people.view_certification"


def employee_of(user) -> Employee | None:
    """Fiche du personnel liée au compte (vivante), ou None."""
    if not getattr(user, "is_authenticated", False):
        return None
    return Employee.objects.filter(user=user).first()


def _perms(*perms: str) -> Callable:
    return lambda user: all(has_perm_somewhere(user, perm) for perm in perms)


def _has_employee(user) -> bool:
    return employee_of(user) is not None


def _leads_team(user) -> bool:
    employee = employee_of(user)
    return employee is not None and Team.objects.filter(leader=employee).exists()


def _site_ids(user, perm: str, filters: WidgetFilters | None = None) -> list:
    """Sites où l'utilisateur détient `perm`, réduits aux sites du filtre de la carte."""
    if filters is None:
        return list(writable_sites(user, perm).values_list("pk", flat=True))
    return flt.site_ids(user, perm, filters)


def _restrict(rows: QuerySet, filters: WidgetFilters, path: str = "asset__path") -> QuerySet:
    """Garde les lignes dont la machine (racine de `path`) est dans le filtre de la carte."""
    keys = flt.machine_keys(filters)
    if keys is None:
        return rows
    return rows.annotate(filter_key=Substr(path, 1, ROOT_LENGTH)).filter(filter_key__in=keys)


def _tz(user) -> ZoneInfo:
    organisation = getattr(user, "organisation", None)
    return ZoneInfo(organisation.timezone if organisation else settings.TIME_ZONE)


def _month_start(day, tz: ZoneInfo) -> datetime:
    return datetime.combine(day.replace(day=1), time.min, tzinfo=tz)


# Mise en forme commune


def _result(code: str, total: int, items: list | None = None, values: list | None = None) -> dict:
    return {"code": code, "total": total, "items": items or [], "values": values or []}


def _value(key: str, label: str, value, unit: str = "") -> dict:
    return {
        "key": key,
        "label": label,
        "value": None if value is None else float(value),
        "unit": unit,
    }


def _target(asset, location) -> str:
    if asset is not None:
        return f"{asset.code} · {asset.name}"
    return location.name if location is not None else ""


def _work_order_item(work_order: WorkOrder, now: datetime) -> dict:
    return {
        "id": work_order.pk,
        "kind": "work_order",
        "code": work_order.code,
        "title": work_order.title,
        "detail": _target(work_order.asset, work_order.location),
        "state": work_order.base_state,
        "state_label": work_order.status.label_for(get_language()),
        "color": work_order.status.color,
        "date": work_order.due_date,
        "overdue": bool(
            work_order.due_date
            and work_order.due_date < now
            and work_order.base_state in OPEN_STATES
        ),
    }


def _request_item(request: WorkRequest) -> dict:
    return {
        "id": request.pk,
        "kind": "work_request",
        "code": request.code,
        "title": request.title,
        "detail": _target(request.asset, request.location),
        "state": request.status,
        "state_label": request.get_status_display(),
        "color": "#dc2626" if request.urgency == Urgency.URGENT else "",
        "date": request.requested_at,
        "overdue": False,
    }


def _work_orders(code: str, rows: QuerySet, now: datetime, values: list | None = None) -> dict:
    """Liste d'OT : en retard d'abord, puis par échéance, puis par priorité."""
    rows = (
        rows.select_related("status", "asset", "location")
        .annotate(
            late=Case(
                When(due_date__lt=now, then=Value(0)), default=Value(1), output_field=IntegerField()
            )
        )
        .order_by("late", F("due_date").asc(nulls_last=True), "priority", "code")
    )
    items = [_work_order_item(row, now) for row in rows[:LIMIT]]
    return _result(code, rows.count(), items, values)


def _open_work_orders(user, filters: WidgetFilters) -> QuerySet:
    rows = WorkOrder.objects.filter(
        site_id__in=_site_ids(user, READ_WO, filters), base_state__in=OPEN_STATES
    )
    return _restrict(rows, filters)


def _without_assignee(rows: QuerySet) -> QuerySet:
    return rows.filter(lead_employee__isnull=True).exclude(assignments__employee__isnull=False)


# Données des widgets


def my_work_orders(user, filters: WidgetFilters) -> dict:
    employee = employee_of(user)
    rows = WorkOrder.objects.filter(base_state__in=OPEN_STATES).filter(
        Q(lead_employee=employee)
        | Q(assignments__employee=employee)
        | Q(time_entries__employee=employee)
    )
    ids = rows.values("pk").distinct()
    return _work_orders("my_work_orders", WorkOrder.objects.filter(pk__in=ids), timezone.now())


def my_time(user, filters: WidgetFilters) -> dict:
    employee = employee_of(user)
    now = timezone.now()
    tz = _tz(user)
    today = now.astimezone(tz).date()
    monday = datetime.combine(today - timedelta(days=today.weekday()), time.min, tzinfo=tz)
    hours = TimeEntry.objects.filter(
        employee=employee, ended_at__isnull=False, started_at__gte=monday
    ).aggregate(total=Coalesce(Sum("hours"), Decimal(0)))["total"]
    running = (
        TimeEntry.objects.filter(employee=employee, ended_at__isnull=True)
        .select_related("work_order__status", "work_order__asset", "work_order__location")
        .order_by("started_at")
    )
    items = [_work_order_item(entry.work_order, now) for entry in running[:LIMIT]]
    values = [_value("week_hours", _("Heures pointées cette semaine"), round(hours, 1), "h")]
    return _result("my_time", len(items), items, values)


def team_work_orders(user, filters: WidgetFilters) -> dict:
    now = timezone.now()
    today = now.astimezone(_tz(user)).date()
    rows = WorkOrder.objects.filter(
        team__in=Team.objects.filter(leader=employee_of(user)), base_state__in=OPEN_STATES
    )
    due_today = sum(
        1
        for due in rows.values_list("due_date", flat=True)
        if due and due.astimezone(_tz(user)).date() == today
    )
    values = [
        _value("today", _("À faire aujourd'hui"), due_today),
        _value("overdue", _("En retard"), rows.filter(due_date__lt=now).count()),
        _value("unassigned", _("Sans intervenant"), _without_assignee(rows).count()),
    ]
    return _work_orders("team_work_orders", rows, now, values)


def overdue_work_orders(user, filters: WidgetFilters) -> dict:
    now = timezone.now()
    rows = _open_work_orders(user, filters).filter(due_date__lt=now)
    return _work_orders("overdue_work_orders", rows, now)


def unassigned_work_orders(user, filters: WidgetFilters) -> dict:
    rows = _without_assignee(
        _restrict(
            WorkOrder.objects.filter(
                site_id__in=_site_ids(user, READ_WO, filters), base_state__in=TO_PREPARE_STATES
            ),
            filters,
        )
    )
    return _work_orders("unassigned_work_orders", rows, timezone.now())


def failures_to_classify(user, filters: WidgetFilters) -> dict:
    """Bloc 1 : défaillances « Autre — à classer » (responsable maintenance, méthodes)."""
    from apps.work.services.failure_triage import PERM, to_classify

    rows = _restrict(
        to_classify(user).filter(site_id__in=_site_ids(user, PERM, filters)), filters
    ).select_related("status")
    now = timezone.now()
    items = []
    for row in rows[:LIMIT]:
        item = _work_order_item(row, now)
        item["detail"] = f"{row.failure_observed} · {_target(row.asset, row.location)}"
        items.append(item)
    return _result("failures_to_classify", rows.count(), items)


def pending_approvals(user, filters: WidgetFilters) -> dict:
    rows = WorkOrder.objects.filter(
        site_id__in=_site_ids(user, "work.approve_workorder", filters),
        base_state=BaseState.WAITING_APPROVAL,
    )
    rows = _restrict(rows, filters)
    return _work_orders("pending_approvals", rows, timezone.now())


def _requests(code: str, rows: QuerySet, *order) -> dict:
    rows = rows.select_related("asset", "location").order_by(*order)
    return _result(code, rows.count(), [_request_item(row) for row in rows[:LIMIT]])


def requests_to_triage(user, filters: WidgetFilters) -> dict:
    rows = _restrict(
        WorkRequest.objects.filter(
            site_id__in=_site_ids(user, "work.triage_workrequest", filters),
            status=RequestStatus.SUBMITTED,
        ),
        filters,
    ).annotate(
        rank=Case(
            When(urgency=Urgency.URGENT, then=Value(0)),
            When(urgency=Urgency.NORMAL, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    )
    return _requests("requests_to_triage", rows, "rank", "requested_at")


def my_requests(user, filters: WidgetFilters) -> dict:
    rows = WorkRequest.objects.filter(requested_by=user).annotate(
        rank=Case(
            When(status=RequestStatus.SUBMITTED, then=Value(0)),
            When(status=RequestStatus.CONVERTED, then=Value(1)),
            default=Value(2),
            output_field=IntegerField(),
        )
    )
    return _requests("my_requests", rows, "rank", "-requested_at")


def stopped_machines_widget(user, filters: WidgetFilters) -> dict:
    if user.organisation_id is None:
        return _result("stopped_machines", 0)
    rows = _restrict(
        stopped_machines(user.organisation).filter(
            site_id__in=_site_ids(user, "assets.view_asset", filters)
        ),
        filters,
        "path",
    ).order_by(F("status_changed_at").desc(nulls_last=True), "code")
    items = [
        {
            "id": machine.pk,
            "kind": "asset",
            "code": machine.code,
            "title": machine.name,
            "detail": machine.status_reason,
            "state": machine.status,
            "state_label": machine.get_status_display(),
            "color": "#dc2626",
            "date": machine.status_changed_at,
            "overdue": False,
        }
        for machine in rows[:LIMIT]
    ]
    return _result("stopped_machines", rows.count(), items)


def wo_by_status(user, filters: WidgetFilters) -> dict:
    rows = (
        _open_work_orders(user, filters)
        .values("status__code", "status__label_fr", "status__label_en", "status__rank")
        .annotate(count=Count("id"))
        .order_by("status__rank", "status__code")
    )
    english = (get_language() or "fr").startswith("en")
    values = [
        _value(
            row["status__code"],
            (
                row["status__label_en"]
                if english and row["status__label_en"]
                else row["status__label_fr"]
            ),
            row["count"],
        )
        for row in rows
    ]
    return _result("wo_by_status", sum(int(row["value"]) for row in values), values=values)


def _hours(rows: QuerySet, field_name: str):
    """Somme d'heures par OT en sous-requête (deux sommes jointes se multiplieraient)."""
    total = rows.values("work_order").annotate(total=Sum(field_name)).values("total")
    decimal = DecimalField(max_digits=12, decimal_places=2)
    return Coalesce(Subquery(total, output_field=decimal), Value(Decimal(0)), output_field=decimal)


def backlog(user, filters: WidgetFilters) -> dict:
    now = timezone.now()
    rows = _restrict(
        WorkOrder.objects.filter(
            site_id__in=_site_ids(user, READ_WO, filters), base_state__in=BACKLOG_STATES
        ),
        filters,
    ).annotate(
        done=_hours(
            TimeEntry.objects.filter(work_order=OuterRef("pk"), ended_at__isnull=False), "hours"
        ),
        assigned=_hours(
            WorkOrderAssignment.objects.filter(work_order=OuterRef("pk")), "planned_hours"
        ),
    )
    remaining = Decimal(0)
    for row in rows:
        planned = row.estimated_hours if row.estimated_hours is not None else row.assigned
        remaining += max(planned - row.done, Decimal(0))
    count = rows.count()
    values = [
        _value("hours", _("Heures prévues restantes"), round(remaining, 1), "h"),
        _value("work_orders", _("OT à réaliser"), count),
    ]
    listed = WorkOrder.objects.filter(pk__in=rows.values("pk"))
    return _work_orders("backlog", listed, now, values)


def parts_to_prepare(user, filters: WidgetFilters) -> dict:
    rows = (
        _restrict(
            WorkOrderPart.objects.filter(
                work_order__site_id__in=_site_ids(user, READ_WO, filters),
                work_order__base_state__in=TO_PREPARE_STATES,
                quantity_used__lt=F("quantity_planned"),
            ),
            filters,
            "work_order__asset__path",
        )
        .select_related("item", "work_order")
        .order_by(F("work_order__planned_start").asc(nulls_last=True), "work_order__code")
    )
    items = []
    for part in rows[:LIMIT]:
        remaining = (part.quantity_planned - part.quantity_used).normalize()
        items.append(
            {
                "id": part.work_order_id,  # la pièce se prépare depuis son OT
                "kind": "item",
                "code": part.item.code if part.item_id else "",
                "title": part.item.name if part.item_id else part.description,
                "detail": f"{remaining:f} · {part.work_order.code}",
                "state": part.work_order.base_state,
                "state_label": "",
                "color": "",
                "date": part.work_order.planned_start,
                "overdue": False,
            }
        )
    return _result("parts_to_prepare", rows.count(), items)


def _scopes(user, filters: WidgetFilters) -> tuple[Scope, Scope, Scope, ZoneInfo]:
    """Mois en cours, mois précédent et 12 derniers mois civils, sur les sites lisibles (réduits
    au filtre de la carte)."""
    tz = _tz(user)
    now = timezone.now()
    today = now.astimezone(tz).date()
    month = _month_start(today, tz)
    previous = _month_start(month.date() - timedelta(days=1), tz)
    first = today.replace(day=1)
    for _month in range(11):
        first = (first - timedelta(days=1)).replace(day=1)
    sites = tuple(_site_ids(user, READ_WO, filters))
    keys = flt.machine_keys(filters)
    return (
        Scope(site_ids=sites, start=month, end=now, tz=tz, machine_keys=keys),
        Scope(site_ids=sites, start=previous, end=month, tz=tz, machine_keys=keys),
        Scope(site_ids=sites, start=_month_start(first, tz), end=now, tz=tz, machine_keys=keys),
        tz,
    )


def _period_scopes(user, filters: WidgetFilters) -> tuple[Scope, Scope]:
    """Période choisie dans le filtre et période précédente de même durée."""
    tz = _tz(user)
    now = timezone.now()
    sites = tuple(_site_ids(user, READ_WO, filters))
    keys = flt.machine_keys(filters)
    start, end = flt.bounds(filters, tz=tz, now=now)
    before_start, before_end = flt.previous_bounds(filters, tz=tz, now=now)
    return (
        Scope(site_ids=sites, start=start, end=end, tz=tz, machine_keys=keys),
        Scope(site_ids=sites, start=before_start, end=before_end, tz=tz, machine_keys=keys),
    )


def site_kpis(user, filters: WidgetFilters) -> dict:
    if filters.period:
        current_scope, previous_scope = _period_scopes(user, filters)
        current = reliability.metrics(current_scope)
        before = reliability.metrics(previous_scope)

        def pair(key, name, field, unit):
            return [
                _value(key, flt.value_label(name, filters), current[field], unit),
                _value(
                    f"{key}_previous",
                    flt.value_label(name, filters, previous=True),
                    before[field],
                    unit,
                ),
            ]

        values = [
            *pair("availability", _("Disponibilité"), "availability", "%"),
            *pair("mtbf", "MTBF", "mtbf_hours", "h"),
            *pair("mttr", "MTTR", "mttr_hours", "h"),
            _value(
                "production_loss",
                flt.value_label(_("Perte de production"), filters),
                current["production_loss"],
                "TND",
            ),
        ]
        return _result("site_kpis", current["failures"], values=values)
    month, _previous, year, _tz_ = _scopes(user, filters)
    current = reliability.metrics(month)
    last_year = reliability.metrics(year)
    values = [
        _value("availability_month", _("Disponibilité du mois"), current["availability"], "%"),
        _value("availability_12m", _("Disponibilité sur 12 mois"), last_year["availability"], "%"),
        _value("mtbf_month", _("MTBF du mois"), current["mtbf_hours"], "h"),
        _value("mtbf_12m", _("MTBF sur 12 mois"), last_year["mtbf_hours"], "h"),
        _value("mttr_month", _("MTTR du mois"), current["mttr_hours"], "h"),
        _value("mttr_12m", _("MTTR sur 12 mois"), last_year["mttr_hours"], "h"),
        _value(
            "production_loss_month",
            _("Perte de production du mois"),
            current["production_loss"],
            "TND",
        ),
    ]
    return _result("site_kpis", current["failures"], values=values)


def month_costs(user, filters: WidgetFilters) -> dict:
    if filters.period:
        current_scope, previous_scope = _period_scopes(user, filters)
        current = costs.totals(current_scope)
        before = costs.totals(previous_scope)
        if not labor_visible(user, current_scope):
            current, before = mask_block(current), mask_block(before)

        def label(name, previous=False):
            return flt.value_label(name, filters, previous=previous)

        values = [
            _value("labor", label(_("Main d'œuvre")), current["labor"], "TND"),
            _value("parts", label(_("Pièces")), current["parts"], "TND"),
            _value("services", label(_("Sous-traitance")), current["services"], "TND"),
            _value("total", label(_("Total")), current["total"], "TND"),
            _value(
                "production_loss",
                label(_("Perte de production")),
                current["production_loss"],
                "TND",
            ),
            _value("total_previous", label(_("Total"), True), before["total"], "TND"),
            _value(
                "production_loss_previous",
                label(_("Perte de production"), True),
                before["production_loss"],
                "TND",
            ),
        ]
        return _result("month_costs", current["work_orders"], values=values)
    month, previous, _year, _tz_ = _scopes(user, filters)
    current = costs.totals(month)
    before = costs.totals(previous)
    if not labor_visible(user, month):
        current, before = mask_block(current), mask_block(before)
    values = [
        _value("labor", _("Main d'œuvre"), current["labor"], "TND"),
        _value("parts", _("Pièces"), current["parts"], "TND"),
        _value("services", _("Sous-traitance"), current["services"], "TND"),
        _value("total", _("Total du mois"), current["total"], "TND"),
        _value("production_loss", _("Perte de production"), current["production_loss"], "TND"),
        _value("total_previous", _("Total du mois précédent"), before["total"], "TND"),
        _value(
            "production_loss_previous",
            _("Perte de production du mois précédent"),
            before["production_loss"],
            "TND",
        ),
    ]
    return _result("month_costs", current["work_orders"], values=values)


def top_machines(user, filters: WidgetFilters) -> dict:
    if filters.period:
        year, _before = _period_scopes(user, filters)
    else:
        _month, _previous, year, _tz_ = _scopes(user, filters)
    rows = reliability.top_assets(year, limit=5)
    items = [
        {
            "id": row["asset_id"],
            "kind": "asset",
            "code": row["code"],
            "title": row["name"],
            "detail": _("%(failures)s défaillance(s) · %(hours)s h d'arrêt")
            % {"failures": row["failures"], "hours": row["downtime_hours"]},
            "state": "",
            "state_label": "",
            "color": "",
            "date": None,
            "overdue": False,
        }
        for row in rows
    ]
    return _result("top_machines", len(items), items)


# Registre et modèles par rôle


@dataclass(frozen=True)
class Widget:
    code: str
    title: str
    data: Callable
    available: Callable = field(default=_perms(READ_WO))
    # Champs du filtre de la carte (E43) ; aucun : carte personnelle, sans bouton « Filtre ».
    fields: tuple[str, ...] = ()
    short_title: str | None = None

    def render(self, user, filters: WidgetFilters | None = None) -> dict:
        filters = filters or WidgetFilters()
        data = self.data(user, filters)
        data["title"] = flt.title(
            str(self.title), str(self.short_title or self.title), filters, user=user
        )
        return data


def on_call(user, filters: WidgetFilters) -> dict:
    """Astreinte (lot 13.2) : personne d'astreinte en cours sur chaque site visible, et le
    prochain tour de l'utilisateur (jours avant son début, 0 s'il est en cours)."""
    from apps.core.models import Site
    from apps.people.models import OnCallShift
    from apps.people.services import oncall

    now = timezone.now()
    items = []
    sites = Site.objects.filter(pk__in=_site_ids(user, VIEW_ON_CALL, filters)).order_by("code")
    for site in sites:
        shift = oncall.current(site, now)
        if shift is None:
            continue
        items.append(
            {
                "id": shift.pk,
                "kind": "on_call_shift",
                "code": site.code,
                "title": shift.employee.full_name,
                "detail": shift.phone,
                "state": "",
                "state_label": "",
                "color": "",
                "date": shift.ends_at,
                "overdue": False,
            }
        )
    next_turn = None
    employee = employee_of(user)
    if employee is not None:
        upcoming = (
            OnCallShift.objects.filter(employee=employee, ends_at__gt=now)
            .order_by("starts_at")
            .first()
        )
        if upcoming is not None:
            tz = _tz(user)
            start = upcoming.starts_at.astimezone(tz).date()
            next_turn = max(0, (start - now.astimezone(tz).date()).days)
    values = [_value("my_next_turn", _("Mon prochain tour dans (jours)"), next_turn)]
    return _result("on_call", len(items), items[:LIMIT], values)


def expiring_certifications(user, filters: WidgetFilters) -> dict:
    """Habilitations à renouveler (lot 14.2) : expirées ou qui expirent sous 60 jours, pour les
    fiches visibles (les siennes, son équipe, son site) ; les expirées d'abord."""
    from apps.people.api.access import visible_employees
    from apps.people.models import Certification

    today = timezone.localdate()
    rows = Certification.objects.filter(
        employee__in=visible_employees(user).filter(status="ACTIVE"),
        expires_on__isnull=False,
        expires_on__lte=today + timedelta(days=60),
    ).select_related("employee", "certification_type")
    site_ids = flt.site_ids(user, VIEW_CERTIFICATION, filters) if filters.sites else None
    if site_ids is not None:
        rows = rows.filter(employee__site_id__in=site_ids)
    rows = list(rows.order_by("expires_on", "employee__last_name"))
    tz = _tz(user)
    items = [
        {
            "id": row.employee_id,
            "kind": "certification",
            "code": row.certification_type.code,
            "title": row.employee.full_name,
            "detail": row.certification_type.name,
            "state": "",
            "state_label": "",
            "color": "#dc2626" if row.expires_on < today else "",
            "date": datetime.combine(row.expires_on, time.min, tzinfo=tz),
            "overdue": row.expires_on < today,
        }
        for row in rows
    ]
    dates = [row.expires_on for row in rows]
    # Lot 23.1 : accueils sécurité (le plus récent de chaque personne et de chaque site).
    from apps.people.models import SafetyInduction

    latest: dict = {}
    inductions = SafetyInduction.objects.filter(
        employee__in=visible_employees(user).filter(status="ACTIVE")
    ).select_related("employee", "site")
    if site_ids is not None:
        inductions = inductions.filter(employee__site_id__in=site_ids)
    for row in inductions:
        key = (row.employee_id, row.site_id)
        if key not in latest or row.valid_until > latest[key].valid_until:
            latest[key] = row
    for row in latest.values():
        if row.valid_until > today + timedelta(days=60):
            continue
        dates.append(row.valid_until)
        items.append(
            {
                "id": row.employee_id,
                "kind": "induction",
                "code": row.site.code,
                "title": row.employee.full_name,
                "detail": _("Accueil sécurité"),
                "state": "",
                "state_label": "",
                "color": "#dc2626" if row.valid_until < today else "",
                "date": datetime.combine(row.valid_until, time.min, tzinfo=tz),
                "overdue": row.valid_until < today,
            }
        )
    items.sort(key=lambda item: (item["date"], item["title"]))
    values = [
        _value("expired", _("Expirées"), sum(1 for day in dates if day < today)),
        _value(
            "within_30",
            _("Sous 30 jours"),
            sum(1 for day in dates if today <= day <= today + timedelta(days=30)),
        ),
    ]
    return _result("expiring_certifications", len(items), items[:LIMIT], values)


VIEW_PPE = "people.view_ppeissue"


def ppe_renewals(user, filters: WidgetFilters) -> dict:
    """EPI à renouveler (lot 23.1) : dotations en cours dont le renouvellement est passé ou tombe
    sous 30 jours, pour les fiches visibles ; les retards d'abord."""
    from apps.people.api.access import visible_employees
    from apps.people.models import PpeIssue

    today = timezone.localdate()
    rows = PpeIssue.objects.filter(
        employee__in=visible_employees(user).filter(status="ACTIVE"),
        returned_on__isnull=True,
        renewal_due_on__isnull=False,
        renewal_due_on__lte=today + timedelta(days=30),
    ).select_related("employee", "ppe_type")
    site_ids = flt.site_ids(user, VIEW_PPE, filters) if filters.sites else None
    if site_ids is not None:
        rows = rows.filter(employee__site_id__in=site_ids)
    rows = list(rows.order_by("renewal_due_on", "employee__last_name"))
    tz = _tz(user)
    items = [
        {
            "id": row.employee_id,
            "kind": "employee",
            "code": row.ppe_type.code,
            "title": row.employee.full_name,
            "detail": f"{row.ppe_type.label_fr}{f' · {row.size}' if row.size else ''}",
            "state": "",
            "state_label": "",
            "color": "#dc2626" if row.renewal_due_on < today else "",
            "date": datetime.combine(row.renewal_due_on, time.min, tzinfo=tz),
            "overdue": row.renewal_due_on < today,
        }
        for row in rows
    ]
    values = [
        _value("late", _("En retard"), sum(1 for row in rows if row.renewal_due_on < today)),
        _value(
            "within_30", _("Sous 30 jours"), sum(1 for row in rows if row.renewal_due_on >= today)
        ),
    ]
    return _result("ppe_renewals", len(items), items[:LIMIT], values)


def component_life(user, filters: WidgetFilters) -> dict:
    """Composants en fin de vie (lot 15, règle 19) : usage depuis le montage rapporté à la durée
    de vie prévue ; ceux qui ont atteint leur seuil d'abord (75 % et plus affichés)."""
    from apps.assets.models import Asset as Node
    from apps.assets.models import AssetStatus
    from apps.assets.services import usage

    rows = (
        Node.objects.filter(
            site_id__in=_site_ids(user, "assets.view_asset", filters),
            node_type="COMPONENT",
            expected_life_value__gt=0,
        )
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .select_related("site__organisation")
    )
    rows = _restrict(rows, filters, "path")
    shown = []
    for component in rows:
        pct = int((usage.life_ratio(component) or 0) * 100)
        if pct >= 75:
            shown.append((pct, usage.alert_threshold(component), component))
    shown.sort(key=lambda row: (-row[0], row[2].code))
    unit = {"HOURS": "h", "CYCLES": _("cycles")}
    items = [
        {
            "id": component.pk,
            "kind": "asset",
            "code": component.code,
            "title": component.name,
            "detail": f"{pct} % ({component.usage_since_install:.0f} / "
            f"{component.expected_life_value:.0f} {unit.get(component.expected_life_unit, '')})",
            "state": "",
            "state_label": "",
            "color": "#dc2626" if pct >= threshold else "#f59e0b",
            "date": None,
            "overdue": pct >= threshold,
        }
        for pct, threshold, component in shown
    ]
    reached = sum(1 for pct, threshold, _component in shown if pct >= threshold)
    values = [_value("reached", _("Au seuil d'alerte"), reached)]
    return _result("component_life", reached, items[:LIMIT], values)


def pm_this_week(user, filters: WidgetFilters) -> dict:
    """PM de la semaine (lot 16.1) : OT préventifs ouverts échus sous 7 jours ou en retard."""
    now = timezone.now()
    rows = _open_work_orders(user, filters).filter(
        pm_plan__isnull=False, due_date__lte=now + timedelta(days=7)
    )
    late = rows.filter(due_date__lt=now).count()
    return _work_orders("pm_this_week", rows, now, [_value("late", _("En retard"), late)])


from apps.analytics import widgets_2b as phase2b  # noqa: E402 (utilise les aides ci-dessus)
from apps.analytics import widgets_people as people_widgets  # noqa: E402 (lot 24)
from apps.analytics import widgets_phase3 as phase3  # noqa: E402 (lot 26.4)
from apps.analytics import widgets_phase4 as phase4  # noqa: E402 (lot 27.1)
from apps.analytics import widgets_rfqs as rfqs  # noqa: E402 (lot 21.1)
from apps.analytics import widgets_rotables as rotables  # noqa: E402 (lot 20.2)
from apps.analytics import widgets_supply as supply  # noqa: E402 (utilise les aides ci-dessus)

ALL = ("site", "family", "machine", "period")
PLACE = ("site", "family", "machine")


WIDGETS = [
    Widget("my_work_orders", _lazy("Mes OT"), my_work_orders, _has_employee),
    Widget("my_time", _lazy("Mon temps"), my_time, _has_employee),
    Widget("team_work_orders", _lazy("OT de mon équipe"), team_work_orders, _leads_team),
    Widget(
        "requests_to_triage",
        _lazy("DI à trier"),
        requests_to_triage,
        _perms("work.triage_workrequest"),
        fields=PLACE,
    ),
    Widget(
        "pending_approvals",
        _lazy("Approbations en attente"),
        pending_approvals,
        _perms("work.approve_workorder"),
        fields=PLACE,
    ),
    Widget("overdue_work_orders", _lazy("OT en retard"), overdue_work_orders, fields=PLACE),
    Widget(
        "unassigned_work_orders",
        _lazy("OT sans intervenant"),
        unassigned_work_orders,
        fields=PLACE,
    ),
    Widget(
        "stopped_machines",
        _lazy("Machines en panne"),
        stopped_machines_widget,
        _perms("assets.view_asset"),
        fields=PLACE,
    ),
    Widget("wo_by_status", _lazy("OT ouverts par statut"), wo_by_status, fields=PLACE),
    Widget("backlog", _lazy("Backlog"), backlog, fields=PLACE),
    Widget(
        "parts_to_prepare",
        _lazy("Pièces à préparer"),
        parts_to_prepare,
        _perms(READ_WO, "inventory.view_item"),
        fields=("site", "machine"),
    ),
    Widget(
        "site_kpis",
        _lazy("Indicateurs du site"),
        site_kpis,
        fields=ALL,
        short_title=_lazy("Indicateurs"),
    ),
    Widget(
        "month_costs", _lazy("Coûts du mois"), month_costs, fields=ALL, short_title=_lazy("Coûts")
    ),
    Widget(
        "top_machines",
        _lazy("Machines les plus en panne"),
        top_machines,
        fields=("site", "family", "period"),
    ),
    Widget("my_requests", _lazy("Mes demandes"), my_requests, _perms("work.add_workrequest")),
    # Personnel (lot 13.2) : astreinte en cours et mon prochain tour.
    Widget("on_call", _lazy("Astreinte"), on_call, _perms(VIEW_ON_CALL), fields=("site",)),
    Widget("pm_this_week", _lazy("PM de la semaine"), pm_this_week, fields=PLACE),
    Widget(
        "failures_to_classify",
        _lazy("Défaillances à classer"),
        failures_to_classify,
        _perms("work.change_failurecode"),
        fields=("site",),
    ),
    Widget(
        "component_life",
        _lazy("Composants en fin de vie"),
        component_life,
        _perms("assets.view_asset"),
        fields=PLACE,
        short_title=_lazy("Fin de vie"),
    ),
    Widget(
        "expiring_certifications",
        _lazy("Habilitations à renouveler"),
        expiring_certifications,
        _perms(VIEW_CERTIFICATION),
        fields=("site",),
        short_title=_lazy("Habilitations"),
    ),
    # Stock et achats (lot 12.2, E45)
    Widget(
        "stock_alerts",
        _lazy("Stock sous les seuils"),
        supply.stock_alerts,
        _perms(supply.VIEW_STOCK),
        fields=("site",),
    ),
    Widget(
        "expected_receipts",
        _lazy("Arrivées attendues"),
        supply.expected_receipts,
        _perms(supply.VIEW_RECEIPT),
        fields=("site",),
    ),
    Widget(
        "counts_to_do",
        _lazy("Inventaires à faire"),
        supply.counts_to_do,
        _perms(supply.VIEW_COUNT),
        fields=("site",),
    ),
    Widget(
        "purchase_requests_to_process",
        _lazy("DA à traiter"),
        supply.purchase_requests_to_process,
        _perms(supply.CHANGE_REQUEST),
        fields=("site",),
    ),
    Widget(
        "purchase_request_approvals",
        _lazy("DA à approuver"),
        supply.purchase_request_approvals,
        supply.holds_an_approval_level,
        fields=("site",),
    ),
    Widget(
        "late_orders",
        _lazy("Commandes en retard ou à risque"),
        supply.late_orders,
        _perms(supply.VIEW_ORDER),
        fields=("site",),
        short_title=_lazy("Commandes en retard"),
    ),
    Widget(
        "supply_risks",
        _lazy("Risques d'approvisionnement"),
        supply.supply_risks_widget,
        _perms(supply.VIEW_SUPPLIER),
        fields=("site",),
        short_title=_lazy("Risques"),
    ),
    Widget(
        "supplier_on_time",
        _lazy("Livraisons fournisseurs à temps"),
        supply.supplier_on_time,
        _perms(supply.VIEW_RECEIPT),
        fields=("site", "period"),
        short_title=_lazy("Livraisons à temps"),
    ),
]
# Phase 2B (lot 19.2, E73)
WIDGETS += [
    Widget(
        "parameter_approvals",
        _lazy("Modifications de paramètres à approuver"),
        phase2b.parameter_approvals,
        _perms(phase2b.APPROVE_CHANGE),
        fields=PLACE,
        short_title=_lazy("Paramètres à approuver"),
    ),
    Widget(
        "parameter_alerts",
        _lazy("Paramètres hors tolérance"),
        phase2b.parameter_alerts,
        _perms(phase2b.VIEW_READING),
        fields=PLACE,
        short_title=_lazy("Hors tolérance"),
    ),
    Widget(
        "assignments_to_reassign",
        _lazy("Affectations à réaffecter"),
        phase2b.assignments_to_reassign,
        _perms(phase2b.PLAN),
        fields=("site",),
        short_title=_lazy("À réaffecter"),
    ),
    Widget(
        "week_load",
        _lazy("Charge de la semaine"),
        phase2b.week_load,
        _perms(phase2b.PLAN),
        fields=("site",),
        short_title=_lazy("Charge"),
    ),
    Widget(
        "training_needs",
        _lazy("Besoins de formation"),
        phase2b.training_needs,
        _perms(phase2b.VIEW_SKILL),
        fields=("site",),
        short_title=_lazy("Formation"),
    ),
]
# Phase 3 (lot 24.1, E79)
WIDGETS += [
    Widget(
        "upcoming_trainings",
        _lazy("Formations à venir"),
        people_widgets.upcoming_trainings,
        _perms(people_widgets.VIEW_TRAINING),
        fields=("site",),
        short_title=_lazy("Formations"),
    ),
    Widget(
        "timesheets_to_validate",
        _lazy("Feuilles de temps à valider"),
        people_widgets.timesheets_to_validate,
        lambda user: any(
            has_perm_somewhere(user, perm) for perm in people_widgets.VALIDATE_TIMESHEETS
        ),
        fields=("site",),
        short_title=_lazy("Feuilles"),
    ),
]
# Phase 3 (lot 20.2, E75)
WIDGETS += [
    Widget(
        "rotable_repairs",
        _lazy("Réparations de rotables"),
        rotables.rotable_repairs,
        _perms(rotables.VIEW_REPAIR),
        fields=("site",),
        short_title=_lazy("Rotables"),
    ),
]
# Phase 3 (lot 21.1, E76)
WIDGETS += [
    Widget(
        "rfqs_in_progress",
        _lazy("Demandes de prix en cours"),
        rfqs.rfqs_in_progress,
        _perms(rfqs.VIEW_RFQ),
        fields=("site",),
        short_title=_lazy("Demandes de prix"),
    ),
]
# Phase 3 (lot 23.1, E78)
WIDGETS += [
    Widget(
        "ppe_renewals",
        _lazy("EPI à renouveler"),
        ppe_renewals,
        _perms(VIEW_PPE),
        fields=("site",),
        short_title=_lazy("EPI"),
    ),
]
# Phase 3 (lot 26.4, E81)
WIDGETS += [
    Widget(
        "open_incidents",
        _lazy("Incidents à traiter"),
        phase3.open_incidents,
        _perms(phase3.VIEW_INCIDENT),
        fields=("site",),
        short_title=_lazy("Incidents"),
    ),
    Widget(
        "fmea_actions",
        _lazy("Actions AMDEC"),
        phase3.fmea_actions,
        _perms(phase3.VIEW_FMEA),
        fields=("site",),
        short_title=_lazy("AMDEC"),
    ),
]
# Phase 4 (lot 27.1, E82)
WIDGETS += [
    Widget(
        "open_alerts",
        _lazy("Alertes ouvertes"),
        phase4.open_alerts,
        _perms(phase4.VIEW_ALERT),
        fields=("site",),
        short_title=_lazy("Alertes"),
    ),
    Widget(
        "machine_health",
        _lazy("Santé des machines"),
        phase4.machine_health,
        _perms(phase4.VIEW_HEALTH),
        fields=("site", "family", "machine"),
        short_title=_lazy("Santé"),
    ),
    Widget(
        "predictive",
        _lazy("Prédictif"),
        phase4.predictive,
        _perms(phase4.VIEW_HEALTH),
        fields=("site", "family", "machine"),
        short_title=_lazy("Prédictif"),
    ),
]
REGISTRY: dict[str, Widget] = {widget.code: widget for widget in WIDGETS}

# Modèles par rôle système, dans l'ordre des rôles (conception 04 § 3.1, widgets de la phase 1).
ROLE_DEFAULTS: dict[str, list[str]] = {
    "admin": [
        "wo_by_status",
        "requests_to_triage",
        "overdue_work_orders",
        "stopped_machines",
        "site_kpis",
    ],
    "maintenance_manager": [
        "requests_to_triage",
        "pending_approvals",
        "purchase_request_approvals",
        "failures_to_classify",
        "overdue_work_orders",
        "stopped_machines",
        "site_kpis",
        "month_costs",
        "on_call",
        "expiring_certifications",
        "component_life",
        "pm_this_week",
        "parameter_approvals",
        "parameter_alerts",
        "training_needs",
        "rotable_repairs",
        "open_incidents",
        "fmea_actions",
        "open_alerts",
        "machine_health",
        "predictive",
    ],
    "planner": [
        "backlog",
        "week_load",
        "assignments_to_reassign",
        "failures_to_classify",
        "unassigned_work_orders",
        "overdue_work_orders",
        "wo_by_status",
        "component_life",
        "pm_this_week",
        "fmea_actions",
        "open_alerts",
        "machine_health",
        "predictive",
    ],
    "team_leader": [
        "team_work_orders",
        "my_work_orders",
        "my_time",
        "overdue_work_orders",
        "on_call",
        "expiring_certifications",
        "pm_this_week",
        "assignments_to_reassign",
        "timesheets_to_validate",
        "open_alerts",
    ],
    "technician": ["my_work_orders", "my_time", "on_call", "expiring_certifications"],
    "storekeeper": [
        "stock_alerts",
        "parts_to_prepare",
        "expected_receipts",
        "counts_to_do",
        "rotable_repairs",
    ],
    "buyer": [
        "purchase_requests_to_process",
        "rfqs_in_progress",
        "late_orders",
        "supply_risks",
    ],
    "hr": ["expiring_certifications", "ppe_renewals", "training_needs", "upcoming_trainings"],
    "hse": ["open_incidents", "ppe_renewals", "expiring_certifications"],
    "requester": ["my_requests"],
    "management": [
        "site_kpis",
        "month_costs",
        "top_machines",
        "stopped_machines",
        "supplier_on_time",
        "supply_risks",
        "open_incidents",
        "machine_health",
    ],
}
