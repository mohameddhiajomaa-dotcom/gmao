"""Instantané de l'application terrain (lot 26.1, E81 ; conception 01 § 6, 03 § 20).

Tout ce dont le technicien a besoin hors-ligne, complet à chaque appel : son profil, ses OT
ouverts (approuvés à terminés, prévus jusqu'à J+7, sans date ou en cours) avec leurs tâches,
consignations, pièces et clôture, les machines et le stock de ses sites, les codes de défaillance
et les symptômes. **Aucun montant** n'y figure (E56)."""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from django.db.models import Prefetch, Q
from django.utils import timezone

from apps.assets.models import Asset, AssetStatus, NodeType
from apps.core.models import LookupValue, Site
from apps.core.rbac import site_access
from apps.inventory.models import (
    ItemStock,
    Reservation,
    ReservationStatus,
    StockPolicy,
    Tracking,
    Warehouse,
)
from apps.locations.models import Location
from apps.work.models import (
    BaseState,
    FailureCode,
    LotoStep,
    TimeEntry,
    WorkOrder,
    WorkOrderPart,
    WorkOrderTask,
    WorkOrderTransition,
)
from apps.work.permissions import EXECUTE, employee_of, has_wo_perm
from apps.work.services.closure import is_corrective

VIEW = "work.view_workorder"
VIEW_STOCK = "inventory.view_itemstock"
STATES = (
    BaseState.APPROVED,
    BaseState.PLANNED,
    BaseState.WAITING_PARTS,
    BaseState.IN_PROGRESS,
    BaseState.COMPLETED,
)
HORIZON_DAYS = 7
LIMIT = 100
ZERO = Decimal(0)


def _site_ids(user) -> list:
    access = site_access(user, VIEW)
    sites = Site.objects.all()
    if user.organisation_id is not None:
        sites = sites.filter(organisation_id=user.organisation_id)
    if not access.all_sites:
        sites = sites.filter(pk__in=access.site_ids)
    return list(sites.values_list("pk", flat=True))


def _stock_sites(user) -> set | None:
    """Sites où l'utilisateur lit le stock (`None` : tous)."""
    access = site_access(user, VIEW_STOCK)
    return None if access.all_sites else set(access.site_ids)


def _places(site_ids) -> dict:
    """Chemin lisible de chaque emplacement de ces sites (« Bât. B › Emboutissage »)."""
    rows = {row.pk: row for row in Location.all_objects.filter(site_id__in=site_ids)}
    return {
        pk: " › ".join(
            [rows[parent].name for parent in row.ancestor_ids if parent in rows] + [row.name]
        )
        for pk, row in rows.items()
    }


def _horizon(user) -> datetime:
    organisation = getattr(user, "organisation", None)
    tz = ZoneInfo(getattr(organisation, "timezone", "") or "Africa/Tunis")
    last_day = timezone.now().astimezone(tz).date() + timedelta(days=HORIZON_DAYS + 1)
    return datetime.combine(last_day, time.min, tzinfo=tz)


class _Transitions:
    """Transitions de l'organisation chargées une fois (Démarrer / Terminer de chaque OT) ;
    droits mémorisés par OT et permission (une seule lecture des affectations par OT)."""

    def __init__(self, organisation_id):
        self.by_source = defaultdict(list)
        self.rights: dict = {}
        rows = (
            WorkOrderTransition.objects.filter(
                organisation_id=organisation_id, to_status__is_active=True
            )
            .select_related("to_status")
            .order_by("comment_required", "to_status__rank")
        )
        for transition in rows:
            self.by_source[transition.from_status_id].append(transition)

    def find(self, user, work_order, base_state, from_status_id=None):
        from apps.work.services.workflow import _applies

        for transition in self.by_source[from_status_id or work_order.status_id]:
            if (
                transition.to_status.base_state == base_state
                and _applies(transition, work_order)
                and self.allowed(user, transition.required_permission, work_order)
            ):
                return transition
        return None

    def allowed(self, user, perm: str, work_order) -> bool:
        key = (perm, work_order.pk)
        if key not in self.rights:
            self.rights[key] = has_wo_perm(user, perm, work_order)
        return self.rights[key]


def _my_work_orders(user, employee, site_ids):
    if employee is None:
        return WorkOrder.objects.none()
    mine = (
        Q(lead_employee=employee)
        | Q(assignments__employee=employee)
        | Q(time_entries__employee=employee, time_entries__ended_at__isnull=True)
    )
    ids = (
        WorkOrder.objects.filter(site_id__in=site_ids, base_state__in=STATES)
        .filter(mine)
        .filter(
            Q(planned_start__isnull=True)
            | Q(planned_start__lt=_horizon(user))
            | Q(base_state=BaseState.IN_PROGRESS)
        )
        .values("pk")
        .distinct()
    )
    return (
        WorkOrder.objects.filter(pk__in=ids)
        .select_related("status", "asset", "location", "wo_type", "site")
        .prefetch_related(
            Prefetch(
                "tasks",
                queryset=WorkOrderTask.objects.select_related("unit").order_by("sequence"),
            ),
            Prefetch("loto_steps", queryset=LotoStep.objects.order_by("phase", "sequence")),
            Prefetch(
                "parts",
                queryset=WorkOrderPart.objects.select_related("item__stock_unit").order_by(
                    "created_at"
                ),
            ),
            "permits",
        )
        .order_by("planned_start", "priority", "code")[:LIMIT]
    )


def _stock_lines(site_ids) -> dict:
    lines = ItemStock.objects.filter(warehouse__site_id__in=site_ids).select_related(
        "warehouse", "item__stock_unit"
    )
    return {(line.item_id, line.warehouse_id): line for line in lines}


def _defaults(site_ids) -> dict:
    rows = Warehouse.objects.filter(site_id__in=site_ids, is_default=True, is_active=True)
    return {row.site_id: row.pk for row in rows}


def _part(part, work_order, lines, defaults, reserved) -> dict:
    item = part.item
    warehouse_id = part.warehouse_id or defaults.get(work_order.site_id)
    available = None
    if item is not None and warehouse_id is not None:
        line = lines.get((item.pk, warehouse_id))
        available = max(line.qty_available, ZERO) if line is not None else ZERO
        held = reserved.get(part.pk)
        if held is not None and held[0] == warehouse_id:
            available += held[1]
    return {
        "id": part.pk,
        "item_id": item.pk if item else None,
        "item_code": item.code if item else "",
        "item_name": item.name if item else part.description,
        "unit": item.stock_unit.code if item and item.stock_unit_id else "",
        "stocked": bool(item and item.stock_policy == StockPolicy.STOCKED),
        "serialized": bool(item and item.tracking == Tracking.SERIAL),
        "warehouse_id": warehouse_id,
        "quantity_planned": part.quantity_planned,
        "quantity_used": part.quantity_used,
        "available": available,
    }


def _work_order(user, wo, *, machines, places, transitions, lines, defaults, reserved, timers):
    asset = wo.asset
    machine = machines.get(asset.ancestor_ids[0]) if asset and asset.ancestor_ids else asset
    location_id = wo.location_id or (asset.location_id if asset else None)
    if location_id is None and machine is not None:
        location_id = machine.location_id
    start = None
    if wo.base_state in (BaseState.IN_PROGRESS, BaseState.COMPLETED):
        can_start = False
    else:
        start = transitions.find(user, wo, BaseState.IN_PROGRESS)
        can_start = start is not None
    if wo.base_state == BaseState.IN_PROGRESS:
        can_complete = transitions.find(user, wo, BaseState.COMPLETED) is not None
    elif start is not None:
        can_complete = (
            transitions.find(user, wo, BaseState.COMPLETED, from_status_id=start.to_status_id)
            is not None
        )
    else:
        can_complete = False
    return {
        "id": wo.pk,
        "code": wo.code,
        "title": wo.title,
        "description": wo.description,
        "priority": wo.priority,
        "work_type": str(wo.wo_type) if wo.wo_type_id else "",
        "base_state": wo.base_state,
        "status_label": wo.status.label_fr if wo.status_id else "",
        "site_id": wo.site_id,
        "asset": (
            {
                "id": asset.pk,
                "code": asset.code,
                "name": asset.name,
                "asset_class_id": (machine or asset).asset_class_id,
            }
            if asset
            else None
        ),
        "place": places.get(location_id, ""),
        "planned_start": wo.planned_start,
        "planned_end": wo.planned_end,
        "due_date": wo.due_date,
        "actual_start": wo.actual_start,
        "actual_end": wo.actual_end,
        "production_stopped": wo.production_stopped,
        "requires_loto": wo.requires_loto,
        "requires_permit": wo.requires_permit,
        "permit_ok": any(permit.is_valid_now for permit in wo.permits.all()),
        "can_execute": transitions.allowed(user, EXECUTE, wo),
        "can_start": can_start,
        "can_complete": can_complete,
        "my_timer_started_at": timers.get(wo.pk),
        "is_corrective": is_corrective(wo),
        "loto_steps": [
            {
                "id": step.pk,
                "phase": step.phase,
                "sequence": step.sequence,
                "isolation_point": step.isolation_point,
                "instruction": step.instruction,
                "done_at": step.done_at,
            }
            for step in wo.loto_steps.all()
        ],
        "tasks": [
            {
                "id": task.pk,
                "sequence": task.sequence,
                "description": task.description,
                "result_type": task.result_type,
                "unit": task.unit.code if task.unit_id else "",
                "expected_min": task.expected_min,
                "expected_max": task.expected_max,
                "result": task.result,
                "measured_value": task.measured_value,
                "comment": task.comment,
                "done_at": task.done_at,
            }
            for task in wo.tasks.all()
        ],
        "parts": [_part(part, wo, lines, defaults, reserved) for part in wo.parts.all()],
        "closure": {
            "failure_class": wo.failure_class_id,
            "failure_problem": wo.failure_problem_id,
            "failure_cause": wo.failure_cause_id,
            "failure_remedy": wo.failure_remedy_id,
            "failure_to_classify": wo.failure_to_classify,
            "failure_observed": wo.failure_observed,
            "completion_report": wo.completion_report,
            "signed_at": wo.signed_at,
            "signed_by_name": wo.signed_by_name,
        },
    }


def _items(lines, stock_sites) -> list[dict]:
    """Articles stockés en stock dans les magasins des sites où l'on peut lire le stock."""
    grouped: dict = {}
    for line in lines.values():
        if stock_sites is not None and line.warehouse.site_id not in stock_sites:
            continue
        item = line.item
        if item.deleted_at is not None or item.stock_policy != StockPolicy.STOCKED:
            continue
        if line.qty_on_hand <= 0:
            continue
        row = grouped.setdefault(
            item.pk,
            {
                "id": item.pk,
                "code": item.code,
                "name": item.name,
                "unit": item.stock_unit.code if item.stock_unit_id else "",
                "serialized": item.tracking == Tracking.SERIAL,
                "warehouses": [],
            },
        )
        row["warehouses"].append(
            {
                "id": line.warehouse_id,
                "code": line.warehouse.code,
                "name": line.warehouse.name,
                "site_id": line.warehouse.site_id,
                "available": max(line.qty_available, ZERO),
            }
        )
    return sorted(grouped.values(), key=lambda row: row["code"])


def snapshot(user) -> dict:
    employee = employee_of(user)
    site_ids = _site_ids(user)
    places = _places(site_ids)
    machine_rows = list(
        Asset.objects.filter(site_id__in=site_ids, node_type=NodeType.MACHINE)
        .exclude(status=AssetStatus.DECOMMISSIONED)
        .order_by("code")
    )
    machines = {machine.pk: machine for machine in machine_rows}
    lines = _stock_lines(site_ids)
    defaults = _defaults(site_ids)
    transitions = _Transitions(user.organisation_id)
    work_orders = list(_my_work_orders(user, employee, site_ids))
    part_ids = [part.pk for wo in work_orders for part in wo.parts.all()]
    reserved = {
        row.work_order_part_id: (row.item_stock.warehouse_id, row.quantity)
        for row in Reservation.objects.filter(
            work_order_part_id__in=part_ids, status=ReservationStatus.ACTIVE
        ).select_related("item_stock")
    }
    timers = (
        dict(
            TimeEntry.objects.filter(employee=employee, ended_at__isnull=True).values_list(
                "work_order_id", "started_at"
            )
        )
        if employee is not None
        else {}
    )
    codes = FailureCode.objects.filter(
        organisation_id=user.organisation_id, is_active=True
    ).prefetch_related("asset_classes")
    return {
        "generated_at": timezone.now(),
        "profile": {
            "user_id": user.pk,
            "full_name": user.full_name,
            "employee_id": employee.pk if employee else None,
            "site_ids": site_ids,
        },
        "work_orders": [
            _work_order(
                user,
                wo,
                machines=machines,
                places=places,
                transitions=transitions,
                lines=lines,
                defaults=defaults,
                reserved=reserved,
                timers=timers,
            )
            for wo in work_orders
        ],
        "machines": [
            {
                "id": machine.pk,
                "code": machine.code,
                "name": machine.name,
                "site_id": machine.site_id,
                "asset_class_id": machine.asset_class_id,
                "place": places.get(machine.location_id, ""),
            }
            for machine in machine_rows
        ],
        "items": _items(lines, _stock_sites(user)),
        "failure_codes": [
            {
                "id": code.pk,
                "level": code.level,
                "code": code.code,
                "label": code.label_fr,
                "parent_id": code.parent_id,
                "asset_class_ids": [row.pk for row in code.asset_classes.all()],
            }
            for code in codes
        ],
        "symptoms": [
            {"id": row.pk, "label": row.label_fr}
            for row in LookupValue.objects.filter(
                organisation_id=user.organisation_id, domain="symptom"
            )
        ],
    }
