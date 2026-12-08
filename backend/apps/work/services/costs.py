"""Coûts de l'OT (SPEC 6, D25, Q4, E32) : heures × coût standard + pièces + sous-traitance ;
la perte de production (arrêt × coût horaire d'arrêt de la machine) est tenue à part."""

from decimal import ROUND_HALF_UP, Decimal

from apps.work.selectors import machine_of

THOUSANDTH = Decimal("0.001")
ZERO = Decimal("0.000")


def _money(value) -> Decimal:
    return Decimal(value).quantize(THOUSANDTH, rounding=ROUND_HALF_UP)


def _sum(values) -> Decimal:
    return _money(sum((value for value in values if value is not None), ZERO))


def production_loss(work_order) -> Decimal | None:
    if not work_order.production_stopped or work_order.downtime_hours is None:
        return None
    machine = machine_of(work_order.asset)
    rate = machine.downtime_cost_per_hour if machine is not None else None
    if rate is None:
        return None
    return _money(Decimal(str(work_order.downtime_hours)) * rate)


def _planned_part_cost(part) -> Decimal | None:
    unit = part.unit_cost
    if unit is None and part.item_id is not None:
        unit = part.item.reference_cost
    return None if unit is None else part.quantity_planned * unit


def _planned(work_order) -> dict:
    from apps.work.services.labor import planned_cost

    labor = _sum(planned_cost(row) for row in work_order.assignments.select_related("employee"))
    parts = _sum(_planned_part_cost(row) for row in work_order.parts.select_related("item"))
    services = _sum(row.estimated_cost for row in work_order.services.all())
    return {"labor": labor, "parts": parts, "services": services, "total": labor + parts + services}


def _actual(work_order) -> dict:
    entries = list(work_order.time_entries.filter(ended_at__isnull=False))
    labor = _sum(entry.cost for entry in entries)
    parts = _sum(row.cost for row in work_order.parts.all())
    services = _sum(row.actual_cost for row in work_order.services.all())
    return {
        "labor": labor,
        "parts": parts,
        "services": services,
        "total": labor + parts + services,
        "labor_incomplete": any(entry.cost is None for entry in entries),
        "parts_incomplete": any(
            row.cost is None and row.quantity_used > 0 for row in work_order.parts.all()
        ),
    }


def refresh(work_order):
    """Recalcule et enregistre les coûts de l'OT (après un pointage, une pièce, une
    sous-traitance, un changement de cible ou d'arrêt)."""
    planned = _planned(work_order)
    actual = _actual(work_order)
    work_order.estimated_cost = planned["total"]
    work_order.labor_cost = actual["labor"]
    work_order.parts_cost = actual["parts"]
    work_order.service_cost = actual["services"]
    work_order.total_cost = actual["total"]
    work_order.labor_cost_incomplete = actual["labor_incomplete"]
    work_order.production_loss = production_loss(work_order)
    work_order.save(
        update_fields=[
            "estimated_cost",
            "labor_cost",
            "parts_cost",
            "service_cost",
            "total_cost",
            "labor_cost_incomplete",
            "production_loss",
        ]
    )
    return work_order


def summary(work_order) -> dict:
    planned = _planned(work_order)
    actual = _actual(work_order)
    machine = machine_of(work_order.asset)
    incomplete = [key for key in ("labor", "parts") if actual.pop(f"{key}_incomplete")]
    hours = work_order.downtime_hours
    return {
        "planned": planned,
        "actual": actual,
        "production_loss": production_loss(work_order),
        "downtime_hours": None if hours is None else round(hours, 2),
        "downtime_cost_per_hour": machine.downtime_cost_per_hour if machine is not None else None,
        "incomplete": incomplete,
    }
